#![forbid(unsafe_code)]

// Compile and type-check references into each direct dependency. No calls
// need to run for this target: it only witnesses whether metadata is usable.
pub fn example<T: serde_core::Serialize>(value: &T) -> serde_json::Result<usize> {
    let runtime = tokio::runtime::Builder::new_current_thread();
    let token = tokio_util::sync::CancellationToken::new();
    let mut buffer = arrayvec::ArrayVec::<u8, 32>::new();
    let mut scratch = smallvec::SmallVec::<[u8; 16]>::new();
    let text = serde_json::to_string(value)?;
    buffer.extend(itoa::Buffer::new().format(text.len()).bytes());
    scratch.extend_from_slice(ryu::Buffer::new().format(1.5_f32).as_bytes());
    token.cancel();
    drop(runtime);
    let at = memchr::memchr(b'0', &buffer).unwrap_or(0);
    Ok(at + scratch.len() + text.chars().filter(|c| unicode_ident::is_xid_start(*c)).count())
}
