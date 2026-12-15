//! Presigned URLs for S3-compatible storage (Cloudflare R2, Backblaze B2,
//! AWS S3), with AWS Signature Version 4 query signing. The marketplace keeps
//! paid files and purchase records in a private bucket and hands buyers a
//! link that works for a few minutes (docs/MARKETPLACE.md, step M2).
//!
//! Only what SARE needs: path-style URLs, `UNSIGNED-PAYLOAD`, GET and PUT.
use sha2::{Digest, Sha256};

/// Where a bucket lives and the key that may use it.
#[derive(Clone)]
pub struct Bucket {
    /// `https://<account>.r2.cloudflarestorage.com`, no trailing `/`.
    pub endpoint: String,
    pub bucket: String,
    /// `auto` for R2.
    pub region: String,
    pub key_id: String,
    pub secret: String,
}
impl std::fmt::Debug for Bucket {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        // Never print the secret.
        f.debug_struct("Bucket")
            .field("endpoint", &self.endpoint)
            .field("bucket", &self.bucket)
            .finish_non_exhaustive()
    }
}

impl Bucket {
    /// A URL for `method` (`GET` or `PUT`) on `key`, valid for `ttl` seconds
    /// from `now` (Unix seconds).
    pub fn presign(&self, method: &str, key: &str, now: u64, ttl: u64) -> String {
        let host = self
            .endpoint
            .trim_start_matches("https://")
            .trim_start_matches("http://");
        let scheme = if self.endpoint.starts_with("http://") {
            "http"
        } else {
            "https"
        };
        let path = format!("/{}/{}", encode(&self.bucket, false), encode(key, true));
        let query = presign_query(
            method,
            host,
            &path,
            &self.region,
            &self.key_id,
            &self.secret,
            now,
            ttl,
        );
        format!("{scheme}://{host}{path}?{query}")
    }
}

/// The signed query string for `method host path`, AWS SigV4 with
/// `UNSIGNED-PAYLOAD` and only `host` signed.
#[allow(clippy::too_many_arguments)]
fn presign_query(
    method: &str,
    host: &str,
    path: &str,
    region: &str,
    key_id: &str,
    secret: &str,
    now: u64,
    ttl: u64,
) -> String {
    let stamp = amz_date(now);
    let day = &stamp[..8];
    let scope = format!("{day}/{region}/s3/aws4_request");
    let credential = encode(&format!("{key_id}/{scope}"), false);
    let query = format!(
        "X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential={credential}&X-Amz-Date={stamp}&X-Amz-Expires={ttl}&X-Amz-SignedHeaders=host"
    );
    let canonical = format!("{method}\n{path}\n{query}\nhost:{host}\n\nhost\nUNSIGNED-PAYLOAD");
    let to_sign = format!(
        "AWS4-HMAC-SHA256\n{stamp}\n{scope}\n{}",
        crate::identity::hex(&Sha256::digest(canonical.as_bytes()))
    );
    let mut key = hmac(format!("AWS4{secret}").as_bytes(), day.as_bytes());
    for part in [region, "s3", "aws4_request"] {
        key = hmac(&key, part.as_bytes());
    }
    let signature = crate::identity::hex(&hmac(&key, to_sign.as_bytes()));
    format!("{query}&X-Amz-Signature={signature}")
}

/// HMAC-SHA256 (RFC 2104).
pub(crate) fn hmac(key: &[u8], message: &[u8]) -> [u8; 32] {
    let mut block = [0u8; 64];
    if key.len() > 64 {
        block[..32].copy_from_slice(&Sha256::digest(key));
    } else {
        block[..key.len()].copy_from_slice(key);
    }
    let pad = |byte: u8| block.map(|b| b ^ byte);
    let inner = Sha256::new()
        .chain_update(pad(0x36))
        .chain_update(message)
        .finalize();
    Sha256::new()
        .chain_update(pad(0x5c))
        .chain_update(inner)
        .finalize()
        .into()
}

/// URI-encode as SigV4 wants: unreserved characters stay, the rest is
/// `%XX`; `/` stays only in object keys.
fn encode(text: &str, keep_slash: bool) -> String {
    let mut out = String::new();
    for byte in text.bytes() {
        match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(byte as char)
            }
            b'/' if keep_slash => out.push('/'),
            _ => out.push_str(&format!("%{byte:02X}")),
        }
    }
    out
}

/// `YYYYMMDDTHHMMSSZ` for Unix seconds (UTC).
fn amz_date(now: u64) -> String {
    let days = (now / 86_400) as i64;
    let secs = now % 86_400;
    // Days since 1970-01-01 to a civil date (Howard Hinnant's algorithm).
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}{month:02}{day:02}T{:02}{:02}{:02}Z",
        secs / 3_600,
        secs % 3_600 / 60,
        secs % 60
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dates_are_utc_civil_dates() {
        assert_eq!(amz_date(0), "19700101T000000Z");
        assert_eq!(amz_date(1_369_353_600), "20130524T000000Z");
        assert_eq!(amz_date(951_782_400), "20000229T000000Z");
        assert_eq!(amz_date(1_797_292_799), "20261214T235959Z");
    }

    #[test]
    fn hmac_matches_rfc_4231() {
        // Test case 2.
        assert_eq!(
            crate::identity::hex(&hmac(b"Jefe", b"what do ya want for nothing?")),
            "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"
        );
        // Test case 6: a key longer than one block.
        assert_eq!(
            crate::identity::hex(&hmac(
                &[0xaa; 131],
                b"Test Using Larger Than Block-Size Key - Hash Key First"
            )),
            "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"
        );
    }

    #[test]
    fn presigned_get_matches_the_aws_example() {
        // "Example: presigned URL" from the AWS SigV4 query-auth docs.
        let query = presign_query(
            "GET",
            "examplebucket.s3.amazonaws.com",
            "/test.txt",
            "us-east-1",
            "AKIAIOSFODNN7EXAMPLE",
            "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
            1_369_353_600,
            86_400,
        );
        assert!(query.ends_with(
            "&X-Amz-Signature=aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404"
        ));
        assert!(query.contains(
            "X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20130524%2Fus-east-1%2Fs3%2Faws4_request"
        ));
    }

    #[test]
    fn bucket_urls_are_path_style_and_hide_the_secret() {
        let bucket = Bucket {
            endpoint: "https://acc.r2.cloudflarestorage.com".into(),
            bucket: "sare-market".into(),
            region: "auto".into(),
            key_id: "id".into(),
            secret: "very-secret".into(),
        };
        let url = bucket.presign("GET", "products/hill race/a.zip", 0, 300);
        assert!(url.starts_with(
            "https://acc.r2.cloudflarestorage.com/sare-market/products/hill%20race/a.zip?X-Amz-Algorithm="
        ));
        assert!(url.contains("X-Amz-Expires=300"));
        assert!(!format!("{bucket:?}").contains("very-secret"));
    }
}
