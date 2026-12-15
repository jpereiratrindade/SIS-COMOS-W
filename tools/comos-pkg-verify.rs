// SPDX-License-Identifier: GPL-3.0-only
//! Bounded, zero-dependency Rust validator for COMOS-PKG manifests and generations.
//! Rejects duplicate keys, unknown/script fields, traversal paths, and ABI/arch mismatches.
#![forbid(unsafe_code)]

use std::collections::{BTreeMap, BTreeSet};
use std::env;
use std::fs::{self, File};
use std::io::Read;
use std::path::{Component, Path};
use std::process;

const MAX_BYTES: usize = 64 * 1024;
const MAX_PAYLOAD_BYTES: u64 = 512 * 1024 * 1024;

fn is_lower_hex(s: &str, len: usize) -> bool {
    s.len() == len && s.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

fn is_pkg_name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 64
        && matches!(s.as_bytes()[0], b'a'..=b'z' | b'0'..=b'9')
        && s.bytes()
            .all(|b| matches!(b, b'a'..=b'z' | b'0'..=b'9' | b'.' | b'_' | b'-'))
}

fn is_store_id(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 128
        && matches!(s.as_bytes()[0], b'a'..=b'z' | b'0'..=b'9')
        && s.bytes()
            .all(|b| matches!(b, b'a'..=b'z' | b'0'..=b'9' | b'.' | b'_' | b'-'))
}

fn is_signer_id(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 64
        && s.bytes()
            .all(|b| matches!(b, b'a'..=b'z' | b'0'..=b'9' | b'.' | b'_' | b'-'))
}

fn is_version(s: &str) -> bool {
    if s.is_empty() || s.len() > 64 {
        return false;
    }
    let core = s.split(['+', '-']).next().unwrap_or("");
    let parts: Vec<&str> = core.split('.').collect();
    if parts.len() != 3 || parts.iter().any(|p| p.is_empty() || !p.bytes().all(|b| b.is_ascii_digit())) {
        return false;
    }
    s.bytes()
        .all(|b| matches!(b, b'0'..=b'9' | b'A'..=b'Z' | b'a'..=b'z' | b'.' | b'+' | b'-'))
}

fn is_token(s: &str, max_len: usize) -> bool {
    !s.is_empty()
        && s.len() <= max_len
        && s.bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'A'..=b'Z' | b'a'..=b'z' | b'.' | b'_' | b'-'))
}

fn is_safe_export_path(s: &str) -> bool {
    if s.is_empty() || s.len() > 256 || s.starts_with('/') || s.contains('\0') {
        return false;
    }
    if !(s.starts_with("bin/")
        || s.starts_with("lib/")
        || s.starts_with("share/")
        || s.starts_with("include/"))
    {
        return false;
    }
    let path = Path::new(s);
    let mut count = 0usize;
    for comp in path.components() {
        match comp {
            Component::Normal(seg) => {
                count += 1;
                if seg.is_empty() {
                    return false;
                }
            }
            _ => return false,
        }
    }
    count >= 2
}

#[derive(Debug)]
enum JsonVal {
    Str(String),
    UInt(u64),
    Array(Vec<String>),
}

struct JsonParser<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> JsonParser<'a> {
    fn new(bytes: &'a [u8]) -> Self {
        Self { bytes, pos: 0 }
    }

    fn skip_ws(&mut self) {
        while self.pos < self.bytes.len() {
            match self.bytes[self.pos] {
                b' ' | b'\n' | b'\r' | b'\t' => self.pos += 1,
                _ => break,
            }
        }
    }

    fn peek(&self) -> Option<u8> {
        self.bytes.get(self.pos).copied()
    }

    fn next(&mut self) -> Result<u8, String> {
        let b = self.peek().ok_or_else(|| "unexpected EOF".to_string())?;
        self.pos += 1;
        Ok(b)
    }

    fn parse_string(&mut self, max_len: usize) -> Result<String, String> {
        if self.next()? != b'"' {
            return Err("expected string".to_string());
        }
        let mut out = String::new();
        while self.pos < self.bytes.len() {
            let b = self.next()?;
            match b {
                b'"' => return Ok(out),
                b'\\' => {
                    let esc = self.next()?;
                    match esc {
                        b'"' => out.push('"'),
                        b'\\' => out.push('\\'),
                        b'/' => out.push('/'),
                        b'b' => out.push('\u{0008}'),
                        b'f' => out.push('\u{000c}'),
                        b'n' => out.push('\n'),
                        b'r' => out.push('\r'),
                        b't' => out.push('\t'),
                        _ => return Err("unsupported JSON escape".to_string()),
                    }
                }
                0x00..=0x1f => return Err("unescaped control character in JSON string".to_string()),
                _ => {
                    if b.is_ascii() {
                        out.push(b as char);
                    } else {
                        return Err("non-ASCII byte in JSON string".to_string());
                    }
                }
            }
            if out.len() > max_len {
                return Err("JSON string exceeds limit".to_string());
            }
        }
        Err("unterminated JSON string".to_string())
    }

    fn parse_uint(&mut self) -> Result<u64, String> {
        let start = self.pos;
        let first = self.peek().ok_or_else(|| "expected integer".to_string())?;
        if !first.is_ascii_digit() {
            return Err("expected unsigned integer".to_string());
        }
        if first == b'0' {
            self.pos += 1;
            if matches!(self.peek(), Some(b'0'..=b'9' | b'.' | b'e' | b'E')) {
                return Err("invalid integer format".to_string());
            }
            return Ok(0);
        }
        while let Some(b) = self.peek() {
            if b.is_ascii_digit() {
                self.pos += 1;
            } else if matches!(b, b'.' | b'e' | b'E') {
                return Err("floating point values not allowed".to_string());
            } else {
                break;
            }
        }
        let s = std::str::from_utf8(&self.bytes[start..self.pos])
            .map_err(|_| "invalid UTF-8 number".to_string())?;
        s.parse::<u64>().map_err(|_| "integer out of range".to_string())
    }

    fn parse_string_array(&mut self) -> Result<Vec<String>, String> {
        if self.next()? != b'[' {
            return Err("expected '['".to_string());
        }
        let mut items = Vec::new();
        self.skip_ws();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Ok(items);
        }
        loop {
            self.skip_ws();
            items.push(self.parse_string(256)?);
            if items.len() > 256 {
                return Err("array exceeds 256 entries".to_string());
            }
            self.skip_ws();
            match self.next()? {
                b',' => continue,
                b']' => break,
                _ => return Err("expected ',' or ']'".to_string()),
            }
        }
        Ok(items)
    }

    fn parse_object(&mut self) -> Result<BTreeMap<String, JsonVal>, String> {
        self.skip_ws();
        if self.next()? != b'{' {
            return Err("expected JSON object".to_string());
        }
        let mut map = BTreeMap::new();
        self.skip_ws();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            self.skip_ws();
            if self.pos != self.bytes.len() {
                return Err("trailing data after JSON object".to_string());
            }
            return Ok(map);
        }
        loop {
            self.skip_ws();
            let key = self.parse_string(64)?;
            if map.contains_key(&key) {
                return Err(format!("duplicate JSON field: {key}"));
            }
            self.skip_ws();
            if self.next()? != b':' {
                return Err("expected ':' after key".to_string());
            }
            self.skip_ws();
            let val = match self.peek() {
                Some(b'"') => JsonVal::Str(self.parse_string(256)?),
                Some(b'0'..=b'9') => JsonVal::UInt(self.parse_uint()?),
                Some(b'[') => JsonVal::Array(self.parse_string_array()?),
                _ => return Err(format!("unsupported JSON value for field: {key}")),
            };
            map.insert(key, val);
            self.skip_ws();
            match self.next()? {
                b',' => continue,
                b'}' => break,
                _ => return Err("expected ',' or '}'".to_string()),
            }
        }
        self.skip_ws();
        if self.pos != self.bytes.len() {
            return Err("trailing data after JSON object".to_string());
        }
        Ok(map)
    }
}

pub fn validate_manifest(
    raw: &[u8],
    expect_abi: Option<&str>,
    expect_arch: Option<&str>,
    expect_role: Option<&str>,
) -> Result<(), String> {
    if raw.len() > MAX_BYTES {
        return Err("manifest exceeds 64 KiB limit".to_string());
    }
    let mut parser = JsonParser::new(raw);
    let obj = parser.parse_object()?;

    let expected: BTreeSet<&str> = [
        "schema",
        "name",
        "version",
        "arch",
        "abi",
        "role",
        "category",
        "license",
        "payload_sha256",
        "payload_bytes",
        "signer",
        "exports",
    ]
    .into_iter()
    .collect();

    if let Some(bad_key) = obj.keys().find(|k| !expected.contains(k.as_str())) {
        return Err(format!("forbidden or unknown manifest field: {bad_key}"));
    }
    if obj.len() != expected.len() {
        return Err("missing required manifest fields".to_string());
    }

    let get_str = |k: &str| -> Result<&str, String> {
        match obj.get(k) {
            Some(JsonVal::Str(s)) => Ok(s.as_str()),
            _ => Err(format!("field {k} must be a string")),
        }
    };
    let get_uint = |k: &str| -> Result<u64, String> {
        match obj.get(k) {
            Some(JsonVal::UInt(n)) => Ok(*n),
            _ => Err(format!("field {k} must be an unsigned integer")),
        }
    };

    if get_str("schema")? != "comos.pkg.manifest.v1" {
        return Err("unsupported manifest schema".to_string());
    }
    if !is_pkg_name(get_str("name")?) {
        return Err("invalid package name".to_string());
    }
    if !is_version(get_str("version")?) {
        return Err("invalid package version".to_string());
    }
    let arch = get_str("arch")?;
    if !matches!(arch, "x86_64" | "noarch") {
        return Err(format!("unsupported arch: {arch}"));
    }
    if let Some(want) = expect_arch {
        if arch != "noarch" && arch != want {
            return Err(format!("arch mismatch: got {arch}, expected {want} or noarch"));
        }
    }
    let abi = get_str("abi")?;
    if !is_token(abi, 64) {
        return Err("invalid abi token".to_string());
    }
    if let Some(want) = expect_abi {
        if abi != want {
            return Err(format!("abi mismatch: got {abi}, expected {want}"));
        }
    }
    let role = get_str("role")?;
    if !matches!(role, "shared" | "workstation" | "server") {
        return Err(format!("invalid role: {role}"));
    }
    if let Some(want) = expect_role {
        if role != "shared" && role != want {
            return Err(format!("role mismatch: got {role}, expected {want} or shared"));
        }
    }
    let cat = get_str("category")?;
    if !matches!(cat, "cdk" | "tool" | "kernel-sis" | "app" | "runtime") {
        return Err(format!("invalid category: {cat}"));
    }
    let lic = get_str("license")?;
    if !is_token(lic, 64) {
        return Err("invalid license token".to_string());
    }
    if !is_lower_hex(get_str("payload_sha256")?, 64) {
        return Err("invalid payload_sha256".to_string());
    }
    let payload_bytes = get_uint("payload_bytes")?;
    if payload_bytes == 0 || payload_bytes > MAX_PAYLOAD_BYTES {
        return Err("payload_bytes out of range".to_string());
    }
    if !is_signer_id(get_str("signer")?) {
        return Err("invalid signer".to_string());
    }
    let exports = match obj.get("exports") {
        Some(JsonVal::Array(a)) => a,
        _ => return Err("exports must be an array".to_string()),
    };
    let mut seen = BTreeSet::new();
    for item in exports {
        if !is_safe_export_path(item) {
            return Err(format!("invalid export path: {item}"));
        }
        if !seen.insert(item.as_str()) {
            return Err(format!("duplicate export path: {item}"));
        }
    }
    Ok(())
}

pub fn validate_generation(raw: &[u8]) -> Result<(), String> {
    if raw.len() > MAX_BYTES {
        return Err("generation file exceeds 64 KiB limit".to_string());
    }
    let mut parser = JsonParser::new(raw);
    let obj = parser.parse_object()?;

    let expected: BTreeSet<&str> = ["schema", "generation", "created_unix", "packages"]
        .into_iter()
        .collect();
    if obj.len() != expected.len() || obj.keys().any(|k| !expected.contains(k.as_str())) {
        return Err("generation field set mismatch".to_string());
    }

    match obj.get("schema") {
        Some(JsonVal::Str(s)) if s == "comos.pkg.generation.v1" => {}
        _ => return Err("unsupported generation schema".to_string()),
    }
    match obj.get("generation") {
        Some(JsonVal::UInt(n)) if *n >= 1 => {}
        _ => return Err("generation number must be >= 1".to_string()),
    }
    match obj.get("created_unix") {
        Some(JsonVal::UInt(n)) if *n >= 1 => {}
        _ => return Err("created_unix must be >= 1".to_string()),
    }
    let pkgs = match obj.get("packages") {
        Some(JsonVal::Array(a)) => a,
        _ => return Err("packages must be an array".to_string()),
    };
    let mut seen = BTreeSet::new();
    for p in pkgs {
        if !is_store_id(p) {
            return Err(format!("invalid store_id in generation: {p}"));
        }
        if !seen.insert(p.as_str()) {
            return Err(format!("duplicate store_id in generation: {p}"));
        }
    }
    Ok(())
}

fn read_regular_bounded(path: &Path) -> Result<Vec<u8>, String> {
    let smeta = fs::symlink_metadata(path).map_err(|e| format!("cannot stat file: {e}"))?;
    if smeta.file_type().is_symlink() || !smeta.file_type().is_file() {
        return Err("regular non-symlink file required".to_string());
    }
    let f = File::open(path).map_err(|e| format!("cannot open file: {e}"))?;
    let fmeta = f.metadata().map_err(|e| format!("cannot fstat file: {e}"))?;
    if !fmeta.file_type().is_file() {
        return Err("regular file required".to_string());
    }
    let mut buf = Vec::new();
    f.take((MAX_BYTES + 1) as u64)
        .read_to_end(&mut buf)
        .map_err(|e| format!("read error: {e}"))?;
    if buf.len() > MAX_BYTES {
        return Err("file exceeds 64 KiB limit".to_string());
    }
    Ok(buf)
}

fn run(args: &[String]) -> Result<String, String> {
    if args.len() < 3 {
        return Err("usage: comos-pkg-verify {manifest|generation} <file> [--expect-abi A] [--expect-arch X] [--expect-role R]".to_string());
    }
    let kind = args[1].as_str();
    let raw = read_regular_bounded(Path::new(&args[2]))?;
    match kind {
        "manifest" => {
            let mut expect_abi: Option<&str> = None;
            let mut expect_arch: Option<&str> = None;
            let mut expect_role: Option<&str> = None;
            let mut i = 3;
            while i < args.len() {
                match args[i].as_str() {
                    "--expect-abi" if i + 1 < args.len() => {
                        expect_abi = Some(args[i + 1].as_str());
                        i += 2;
                    }
                    "--expect-arch" if i + 1 < args.len() => {
                        expect_arch = Some(args[i + 1].as_str());
                        i += 2;
                    }
                    "--expect-role" if i + 1 < args.len() => {
                        expect_role = Some(args[i + 1].as_str());
                        i += 2;
                    }
                    other => return Err(format!("unknown option: {other}")),
                }
            }
            validate_manifest(&raw, expect_abi, expect_arch, expect_role)?;
            Ok("manifest".to_string())
        }
        "generation" if args.len() == 3 => {
            validate_generation(&raw)?;
            Ok("generation".to_string())
        }
        _ => Err(format!("unsupported verification kind or arguments: {kind}")),
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    match run(&args) {
        Ok(kind) => println!("VALID: {kind}"),
        Err(err) => {
            eprintln!("INVALID: {err}");
            process::exit(1);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const VALID_MANIFEST: &[u8] = br#"{
  "schema": "comos.pkg.manifest.v1",
  "name": "comos-cdk-core",
  "version": "0.1.0",
  "arch": "x86_64",
  "abi": "comos-abi-1",
  "role": "shared",
  "category": "cdk",
  "license": "GPL-3.0-only",
  "payload_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "payload_bytes": 1024,
  "signer": "comos-local-dev",
  "exports": ["bin/comos-cdk-ext"]
}"#;

    #[test]
    fn valid_manifest_and_abi_role_checks() {
        assert!(validate_manifest(VALID_MANIFEST, Some("comos-abi-1"), Some("x86_64"), Some("workstation")).is_ok());
        assert!(validate_manifest(VALID_MANIFEST, Some("comos-abi-1"), Some("x86_64"), Some("server")).is_ok());
        assert!(validate_manifest(VALID_MANIFEST, Some("comos-abi-2"), Some("x86_64"), Some("workstation")).is_err());
        assert!(validate_manifest(VALID_MANIFEST, Some("comos-abi-1"), Some("aarch64"), Some("workstation")).is_err());
    }

    #[test]
    fn reject_scripts_duplicates_and_bad_exports() {
        let with_script = br#"{
  "schema": "comos.pkg.manifest.v1",
  "name": "evil",
  "version": "0.1.0",
  "arch": "x86_64",
  "abi": "comos-abi-1",
  "role": "shared",
  "category": "tool",
  "license": "GPL-3.0-only",
  "payload_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "payload_bytes": 10,
  "signer": "s",
  "exports": ["bin/x"],
  "postinst": "id"
}"#;
        assert!(validate_manifest(with_script, None, None, None).is_err());

        let dup_key = br#"{"schema":"comos.pkg.manifest.v1","schema":"comos.pkg.manifest.v1","name":"a","version":"0.1.0","arch":"noarch","abi":"comos-abi-1","role":"shared","category":"tool","license":"MIT","payload_sha256":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","payload_bytes":1,"signer":"s","exports":[]}"#;
        assert!(validate_manifest(dup_key, None, None, None).is_err());

        let bad_export = br#"{"schema":"comos.pkg.manifest.v1","name":"a","version":"0.1.0","arch":"noarch","abi":"comos-abi-1","role":"shared","category":"tool","license":"MIT","payload_sha256":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","payload_bytes":1,"signer":"s","exports":["bin/../etc/passwd"]}"#;
        assert!(validate_manifest(bad_export, None, None, None).is_err());

        let outside_export = br#"{"schema":"comos.pkg.manifest.v1","name":"a","version":"0.1.0","arch":"noarch","abi":"comos-abi-1","role":"shared","category":"tool","license":"MIT","payload_sha256":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","payload_bytes":1,"signer":"s","exports":["etc/shadow"]}"#;
        assert!(validate_manifest(outside_export, None, None, None).is_err());
    }

    #[test]
    fn valid_and_invalid_generations() {
        let gen_ok = br#"{"schema":"comos.pkg.generation.v1","generation":1,"created_unix":1790000000,"packages":["comos-cdk-core-0.1.0-0123456789ab"]}"#;
        assert!(validate_generation(gen_ok).is_ok());

        let gen_zero = br#"{"schema":"comos.pkg.generation.v1","generation":0,"created_unix":1790000000,"packages":[]}"#;
        assert!(validate_generation(gen_zero).is_err());

        let gen_dup = br#"{"schema":"comos.pkg.generation.v1","generation":2,"created_unix":1790000000,"packages":["a-1","a-1"]}"#;
        assert!(validate_generation(gen_dup).is_err());
    }
}

