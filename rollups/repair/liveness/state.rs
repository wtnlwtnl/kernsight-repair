// The companion script inserts the data declarations and two methods
// verbatim from the original and patched sources. The mutant methods
// differ by one condition each.
#![feature(rustc_private)]
extern crate rustc_data_structures;
extern crate rustc_index;
extern crate rustc_span;

use rustc_data_structures::fx::FxHashSet;
use rustc_index::{Idx, bit_set::GrowableBitSet};
use rustc_span::def_id::LocalDefId;
use std::collections::{BTreeSet, VecDeque};

// __DEFINITIONS__

#[derive(Default)]
struct Old {
    scanned: FxHashSet<ScannedItem>,
}
impl Old {
    // __ORIGINAL__
}

#[derive(Default)]
struct Candidate {
    scanned_live: GrowableBitSet<LocalDefId>,
    scanned_allowed: GrowableBitSet<LocalDefId>,
    scanned_with_site: FxHashSet<ScannedItem>,
}
impl Candidate {
    // __CANDIDATE__
    // __SUPPRESS__
    // __MERGE__
}

type Visit = (LocalDefId, ComesFromAllowExpect, Option<LocalDefId>);
type Step = fn(&mut Candidate, LocalDefId, ComesFromAllowExpect, Option<LocalDefId>) -> bool;

fn input(n: u8) -> Visit {
    let id = LocalDefId::new(64);
    let prop = if n % 2 == 0 { ComesFromAllowExpect::No } else { ComesFromAllowExpect::Yes };
    let site = if n < 2 { None } else { Some(LocalDefId::new((n / 2) as usize)) };
    (id, prop, site)
}

fn signature(old: &Old, new: &Candidate) -> u16 {
    // Full set membership for the finite domain, including each bit of the new sets.
    let mut bits = 0;
    for i in 0..6 {
        let (id, propagated, trivial_usage_site) = input(i);
        let key = ScannedItem { id, propagated, trivial_usage_site };
        bits |= (old.scanned.contains(&key) as u16) << i;
        bits |= (new.scanned_with_site.contains(&key) as u16) << (i + 6);
    }
    bits |= (new.scanned_live.contains(input(0).0) as u16) << 12;
    bits |= (new.scanned_allowed.contains(input(0).0) as u16) << 13;
    bits
}

fn apply(old: &mut Old, new: &mut Candidate, call: Visit, step: Step) -> bool {
    let (id, prop, site) = call;
    old.should_skip_scanning_id(id, prop, site) == step(new, id, prop, site)
}

fn exhaustive(step: Step) -> Result<(usize, usize), Vec<u8>> {
    let mut states = BTreeSet::from([0]);
    let mut agenda = VecDeque::from([Vec::<u8>::new()]);
    let mut edges = 0;
    while let Some(prefix) = agenda.pop_front() {
        for extra in 0..6 {
            let mut old = Old::default();
            let mut new = Candidate::default();
            let mut trace = prefix.clone();
            trace.push(extra);
            edges += 1;
            for i in &trace {
                if !apply(&mut old, &mut new, input(*i), step) {
                    return Err(trace);
                }
            }
            if states.insert(signature(&old, &new)) {
                agenda.push_back(trace);
            }
        }
    }
    Ok((states.len(), edges))
}

fn stress() -> usize {
    let mut seed = 734361_u64;
    let mut old = Old::default();
    let mut new = Candidate::default();
    let boundary = [0, 31, 32, 63, 64, 65, 127, 128, 1023, 65535, 65536, 65537, 1 << 20];
    for i in 0..200000 {
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let k = (seed >> 32) as usize;
        let pos = if i % 17 == 0 { boundary[(i / 17) % boundary.len()] } else { k % 20000 };
        let (_, prop, site) = input(((seed >> 22) % 6) as u8);
        let visit = (LocalDefId::new(pos), prop, site);
        assert!(apply(&mut old, &mut new, visit, Candidate::should_skip_scanning_id));
    }
    200000
}

fn main() {
    let (states, edges) = exhaustive(Candidate::should_skip_scanning_id).unwrap();
    let suppress = exhaustive(Candidate::suppress).unwrap_err();
    let merge = exhaustive(Candidate::merge).unwrap_err();
    println!("states {}", states);
    println!("edges {}", edges);
    println!("stress {}", stress());
    println!("suppress {} {}", suppress[0], suppress[1]);
    println!("merge {} {}", merge[0], merge[1]);
    assert_eq!((suppress.len(), merge.len()), (2, 2));
}
