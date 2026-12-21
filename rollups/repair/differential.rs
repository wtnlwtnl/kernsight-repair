// Compile against the actual rustc_span built with the ordered patch.
#![feature(rustc_private)]
extern crate rustc_span;

use rustc_span::def_id::CRATE_DEF_ID;
use rustc_span::hygiene::Transparency;
use rustc_span::{BytePos, LocalExpnId, Span, SyntaxContext, create_default_session_globals_then};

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
        // Allocate two distinct non-root contexts. The last one is beyond
        // the 16-bit context field. Empty expansion metadata is sufficient
        // for opaque marks and joins without metavariable substitutions.
        let fresh = || {
            SyntaxContext::root().apply_mark(
                LocalExpnId::fresh_empty().to_expn_id(),
                Transparency::Opaque,
            )
        };
        let first = fresh();
        for _ in 0..65535 {
            fresh();
        }
        let late = fresh();
        assert!(!first.is_root() && !late.is_root() && first != late);
        let mut marked = cases.clone();
        for ctxt in [first, late] {
            for &s in &cases {
                let t = s.with_ctxt(ctxt);
                assert!(t.ctxt() == ctxt);
                marked.push(t);
            }
        }
        let mut n_marked = 0;
        for (i, &left) in marked.iter().enumerate() {
            for (j, &right) in marked.iter().enumerate() {
                if i >= cases.len() || j >= cases.len() {
                    check(left, right);
                    n_marked += 1;
                }
            }
        }
        println!("marked {n_marked}");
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
