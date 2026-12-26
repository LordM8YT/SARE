//! Encrypted game connections (protocol 9).
//!
//! `Hello` and `Welcome` each carry a fresh X25519 public key. Both sides
//! derive one ChaCha20-Poly1305 key per direction from the shared secret and
//! both public keys, and every frame after `Welcome` is sealed with a counter
//! nonce. When the server has an identity key, its `Welcome` signature also
//! covers both public keys (identity.rs), so a player who checks the server's
//! key also knows nobody sits in the middle.
//!
//! The same handshake keys the connection's UDP packets ([`Datagrams`]).
use chacha20poly1305::aead::{Aead, KeyInit, Payload};
use chacha20poly1305::{ChaCha20Poly1305, Key, Nonce};
use sha2::{Digest, Sha256};
use x25519_dalek::{PublicKey, StaticSecret};

/// Authentication tag added to every sealed frame.
pub const TAG: usize = 16;
const DOMAIN: &[u8] = b"SARE wire 1";

/// One side's key for a single connection.
pub struct Exchange {
    secret: StaticSecret,
    public: [u8; 32],
}
impl Exchange {
    pub fn generate() -> Self {
        let mut seed = [0_u8; 32];
        getrandom::fill(&mut seed).expect("operating system random numbers");
        let secret = StaticSecret::from(seed);
        let public = PublicKey::from(&secret).to_bytes();
        Self { secret, public }
    }
    pub fn public_hex(&self) -> String {
        crate::identity::hex(&self.public)
    }
    /// The keys for this connection, or `None` for a malformed or
    /// low-order peer key (which would give a guessable secret).
    pub fn finish(self, peer: &str, client: bool) -> Option<Keys> {
        let peer = crate::identity::unhex::<32>(peer)?;
        let shared = self.secret.diffie_hellman(&PublicKey::from(peer));
        if !shared.was_contributory() {
            return None;
        }
        let (client_key, server_key) = if client {
            (self.public, peer)
        } else {
            (peer, self.public)
        };
        let mut root = Sha256::new();
        root.update(DOMAIN);
        root.update(shared.as_bytes());
        root.update(client_key);
        root.update(server_key);
        let root = root.finalize();
        let direction = |label: &[u8]| {
            let mut hash = Sha256::new();
            hash.update(root);
            hash.update(label);
            ChaCha20Poly1305::new(Key::from_slice(&hash.finalize()))
        };
        let (up, down) = (direction(b"client->server"), direction(b"server->client"));
        let (send, recv) = if client { (up, down) } else { (down, up) };
        let (up, down) = (
            direction(b"client->server datagrams"),
            direction(b"server->client datagrams"),
        );
        let (packets_out, packets_in) = if client { (up, down) } else { (down, up) };
        Some(Keys {
            send,
            recv,
            sent: 0,
            received: 0,
            datagrams: Some(Datagrams {
                send: packets_out,
                recv: packets_in,
                sent: 0,
                newest: 0,
                window: 0,
            }),
        })
    }
}

pub struct Keys {
    send: ChaCha20Poly1305,
    recv: ChaCha20Poly1305,
    sent: u64,
    received: u64,
    /// For the UDP side of this connection; taken once.
    pub datagrams: Option<Datagrams>,
}

/// First byte of a sealed UDP packet. Console packets (rcon) start with
/// 0xff on the same port.
pub const PACKET: u8 = 0x53;
const PACKET_HEADER: usize = 1 + 4 + 8;
/// Bytes a sealed packet adds to its contents.
pub const PACKET_EXTRA: usize = PACKET_HEADER + TAG;
/// Seals UDP packets. They may be lost or reordered, so each carries its
/// own counter; repeated ones are refused.
pub struct Datagrams {
    send: ChaCha20Poly1305,
    recv: ChaCha20Poly1305,
    sent: u64,
    /// Highest counter received, and which of the 128 up to it were.
    newest: u64,
    window: u128,
}
/// The player ID a sealed packet names (not yet checked).
pub fn packet_id(packet: &[u8]) -> Option<u32> {
    if packet.len() < PACKET_EXTRA || packet[0] != PACKET {
        return None;
    }
    Some(u32::from_le_bytes(packet[1..5].try_into().ok()?))
}
impl Datagrams {
    pub fn seal(&mut self, id: u32, data: &[u8]) -> Vec<u8> {
        self.sent += 1;
        let mut packet = Vec::with_capacity(data.len() + PACKET_EXTRA);
        packet.push(PACKET);
        packet.extend(id.to_le_bytes());
        packet.extend(self.sent.to_le_bytes());
        let sealed = self
            .send
            .encrypt(
                &nonce(self.sent),
                Payload {
                    msg: data,
                    aad: &packet,
                },
            )
            .expect("ChaCha20-Poly1305 seals any packet size we send");
        packet.extend(sealed);
        packet
    }
    /// The contents and whether this is the newest packet so far; `None`
    /// when it is not from the peer, was changed, or came before.
    pub fn open(&mut self, packet: &[u8]) -> Option<(Vec<u8>, bool)> {
        packet_id(packet)?;
        let (header, sealed) = packet.split_at(PACKET_HEADER);
        let counter = u64::from_le_bytes(header[5..].try_into().ok()?);
        if counter == 0 {
            return None;
        }
        let back = self.newest.saturating_sub(counter);
        if counter <= self.newest && (back >= 128 || self.window & (1 << back) != 0) {
            return None;
        }
        let data = self
            .recv
            .decrypt(
                &nonce(counter),
                Payload {
                    msg: sealed,
                    aad: header,
                },
            )
            .ok()?;
        let newest = counter > self.newest;
        if newest {
            let ahead = counter - self.newest;
            self.window = if ahead >= 128 {
                0
            } else {
                self.window << ahead
            };
            self.newest = counter;
            self.window |= 1;
        } else {
            self.window |= 1 << back;
        }
        Some((data, newest))
    }
}
fn nonce(counter: u64) -> Nonce {
    let mut bytes = [0_u8; 12];
    bytes[..8].copy_from_slice(&counter.to_le_bytes());
    *Nonce::from_slice(&bytes)
}
impl Keys {
    pub fn seal(&mut self, data: &[u8]) -> Vec<u8> {
        let sealed = self
            .send
            .encrypt(&nonce(self.sent), data)
            .expect("ChaCha20-Poly1305 seals any frame size we send");
        self.sent += 1;
        sealed
    }
    /// The frame's contents, or `None` when it was changed, replayed,
    /// dropped or reordered on the way.
    pub fn open(&mut self, data: &[u8]) -> Option<Vec<u8>> {
        let opened = self.recv.decrypt(&nonce(self.received), data).ok()?;
        self.received += 1;
        Some(opened)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn both_sides_agree_and_tampering_or_replay_fails() {
        let (client, server) = (Exchange::generate(), Exchange::generate());
        let (client_public, server_public) = (client.public_hex(), server.public_hex());
        let mut c = client.finish(&server_public, true).unwrap();
        let mut s = server.finish(&client_public, false).unwrap();
        let sealed = c.seal(b"hello");
        assert_ne!(&sealed[..5], b"hello");
        assert_eq!(s.open(&sealed).unwrap(), b"hello");
        // The same frame again is a replay.
        assert!(s.open(&sealed).is_none());
        let mut changed = c.seal(b"pose");
        changed[0] ^= 1;
        assert!(s.open(&changed).is_none());
        let reply = s.seal(b"welcome back");
        assert_eq!(c.open(&reply).unwrap(), b"welcome back");
        // Directions use different keys: a client frame can't be reflected.
        let mut c2 = Exchange::generate()
            .finish(&Exchange::generate().public_hex(), true)
            .unwrap();
        let own = c2.seal(b"x");
        assert!(c2.open(&own).is_none());
    }
    #[test]
    fn datagrams_survive_loss_and_reordering_but_not_replay_or_change() {
        let (client, server) = (Exchange::generate(), Exchange::generate());
        let (client_public, server_public) = (client.public_hex(), server.public_hex());
        let mut c = client.finish(&server_public, true).unwrap();
        let mut s = server.finish(&client_public, false).unwrap();
        let (mut c, mut s) = (c.datagrams.take().unwrap(), s.datagrams.take().unwrap());
        let packets: Vec<Vec<u8>> = (0..300_u32).map(|i| c.seal(7, &i.to_le_bytes())).collect();
        assert_eq!(packet_id(&packets[0]), Some(7));
        let contents = |i: u32| i.to_le_bytes().to_vec();
        assert_eq!(s.open(&packets[2]), Some((contents(2), true)));
        assert_eq!(s.open(&packets[0]), Some((contents(0), false)));
        assert_eq!(s.open(&packets[0]), None, "replay");
        assert_eq!(s.open(&packets[2]), None, "replay");
        for at in [0, 3, 9, 20] {
            let mut changed = packets[5].clone();
            changed[at] ^= 1;
            assert_eq!(s.open(&changed), None);
        }
        assert_eq!(s.open(&packets[299]), Some((contents(299), true)));
        assert_eq!(s.open(&packets[100]), None, "too old to check");
        assert_eq!(s.open(&packets[172]), Some((contents(172), false)));
        assert_eq!(s.open(&packets[172]), None, "replay");
        // The server's own packets cannot be sent back to it.
        let own = s.seal(7, b"x");
        assert_eq!(s.open(&own), None);
        assert_eq!(c.open(&own), Some((b"x".to_vec(), true)));
    }
    #[test]
    fn low_order_keys_are_refused() {
        assert!(Exchange::generate()
            .finish(&"00".repeat(32), false)
            .is_none());
        assert!(Exchange::generate().finish("zz", false).is_none());
    }
}
