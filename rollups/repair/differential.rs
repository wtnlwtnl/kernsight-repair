// Compile against the actual rustc_span built with the ordered patch.
#![feature(rustc_private)]
extern crate rustc_span;

use rustc_span::def_id::CRATE_DEF_ID;
use rustc_span::{BytePos, Span, SyntaxContext, create_default_session_globals_then};

fn span(start: u32, len: u32, parent: bool) -> Span {
    Span::new(
        BytePos(start),
        BytePos(start.checked_add(len).unwrap()),
        SyntaxContext::root(),
        parent.then_some(CRATE_DEF_ID),
    )
}

fn check(a: Span, b: Span) {
    let expected = a.to(b);
    let actual = a.to_path_component(b);
    assert!(actual == expected, "path join differs from the usual join");
}

fn generated(seed: &mut u64) -> u32 {
    // Stable test inputs on any host.
    *seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
    (*seed >> 32) as u32
}

fn main() {
    create_default_session_globals_then(|| {
        let mut cases = Vec::new();
        for start in [0, 1, 29, 32766, 32767, 32768, 65535, 1 << 24, u32::MAX - 65537, u32::MAX] {
            for len in [0, 1, 2, 31, 255, 4095, 32766, 32767, 32768, 32769, 65535, 65537] {
                if start.checked_add(len).is_some() {
                    for parent in [false, true] {
                        cases.push(span(start, len, parent));
                    }
                }
            }
        }
        for &left in &cases {
            for &right in &cases {
                check(left, right);
            }
        }
        println!("boundary {}", cases.len() * cases.len());
        let mut state = 165047;
        let n = 100_000;
        for _ in 0..n {
            let pos = generated(&mut state) % (u32::MAX - 131072);
            let len = generated(&mut state) & 32767;
            let offset = generated(&mut state) & 32767;
            let next = generated(&mut state) & 32767;
            let a = span(pos, len, false);
            let b = span(pos + offset, next, false);
            check(a, b);
            check(b, a);
            check(a, span(pos + len, 2, false));
            check(a, span(pos + len + 2, next, false));
        }
        println!("generated {}", n * 4);
    });
}
