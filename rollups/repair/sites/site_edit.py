"""Construct two independent changes to Rust's treatment of trivial reads.

The Rust snippets and patch context derive from rust-lang/rust (see
../RUST-LICENSE-MIT.txt). Keep the checking code out of all timed variants.
"""

from __future__ import annotations

import difflib
import hashlib
import json
from pathlib import Path

PASS = "compiler/rustc_passes/src/dead.rs"
QUERY = "compiler/rustc_middle/src/middle/dead_code.rs"
FILES = (PASS, QUERY)
TIMED = ("collect", "store", "inline")
NAMES = (*TIMED, "verify")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

RECORD = "    sites_by_defid: LocalDefIdMap<FxHashSet<LocalDefId>>,"
UPDATE = "                    self.sites_by_defid.entry(def_id).or_default().insert(site);"
REMOVE = "                self.sites_by_defid.remove(&def_id);"
BIND = "        let sites_by_defid = self"
SEAL = "        DeadCodeLivenessSnapshot { live: self.live, sites_by_defid, sites: self.sites }"

SINGLE = """// A generated method can be the only reader of many different fields.
// Allocate a set only once there are two distinct readers of this field.
#[derive(Clone)]
enum ReadSites {
    One(LocalDefId),
    Many(FxHashSet<LocalDefId>),
}

impl ReadSites {
    fn record(&mut self, site: LocalDefId) {
        match self {
            Self::One(first) if *first == site => {}
            Self::One(first) => {
                let mut sites = FxHashSet::default();
                sites.insert(*first);
                sites.insert(site);
                *self = Self::Many(sites);
            }
            Self::Many(sites) => {
                sites.insert(site);
            }
        }
    }
}
"""

NEW_INSERT = """                    self.sites_by_defid
                        .entry(def_id)
                        .and_modify(|sites| sites.record(site))
                        .or_insert(ReadSites::One(site));"""
OLD_SORT = """                #[expect(rustc::potential_query_instability)]
                let mut site_ids = site_ids.iter().copied().collect::<Vec<_>>();
                site_ids.sort_unstable_by_key(|id| tcx.def_path_hash(id.to_def_id()));
                (*def_id, site_ids)"""
SINGLE_SORT = """                let ordered = match site_ids {
                    ReadSites::One(site) => @ONE@,
                    ReadSites::Many(many) => {
                        #[expect(rustc::potential_query_instability)]
                        let mut ordered = many.iter().copied().collect::<@TYPE@>();
                        ordered.sort_unstable_by_key(|id| tcx.def_path_hash(id.to_def_id()));
                        ordered
                    }
                };
                (*def_id, ordered)"""

# Preserve a reference map in this untimed build, including both kinds of
# update. Compare every ordered output and the domains before logging counts.
CHECKER = """        assert_eq!(self.reference_sites.len(), sites_by_defid.len());
        assert!(self.reference_sites.items().all(|(id, sites)| {
            #[expect(rustc::potential_query_instability)]
            let mut reference = sites.iter().copied().collect::<Vec<_>>();
            reference.sort_unstable_by_key(|site| tcx.def_path_hash(site.to_def_id()));
            sites_by_defid.get(id).unwrap().as_slice() == reference.as_slice()
                && !self.live.contains(id)
        }));
        if std::env::var_os("KSR_CHECK_SITES").is_some() {
            let n = sites_by_defid.len();
            let singles = sites_by_defid.items().filter(|(_, sites)| sites.len() == 1).count();
            let pairs: usize = sites_by_defid.items().map(|(_, sites)| sites.len()).sum();
            eprintln!("KSR_CHECK_SITES {n} {singles} {pairs}");
        }"""


def once(s, x, y):
    if s.count(x) != 1:
        raise ValueError(f"expected exactly one copy of {x[:60]!r}")
    return s.replace(x, y)


def edit(files, name):
    if name not in NAMES or set(files) != set(FILES):
        raise ValueError("unexpected site edit")
    collect = name != "store"
    inline = name != "collect"
    check = name == "verify"
    dead = files[PASS].decode()
    query = files[QUERY].decode()
    if inline:
        query = once(
            query,
            "use rustc_span::Span;",
            """use rustc_span::Span;
use smallvec::SmallVec;

/// Most fields recorded from a derive have just one observed read site.
pub type OrderedReadSites = SmallVec<[LocalDefId; 1]>;""",
        )
        query = once(
            query,
            "sites_by_defid: LocalDefIdMap<Vec<LocalDefId>>",
            "sites_by_defid: LocalDefIdMap<OrderedReadSites>",
        )
        dead = once(
            dead,
            "use rustc_middle::middle::dead_code::{DeadCodeLivenessSnapshot, DeadCodeLivenessSummary};",
            """use rustc_middle::middle::dead_code::{
    DeadCodeLivenessSnapshot, DeadCodeLivenessSummary, OrderedReadSites,
};""",
        )
    if collect:
        point = "#[derive(Default, Clone)]\nstruct LiveSymbols"
        dead = once(dead, point, SINGLE + "\n" + point)
        rep = "    sites_by_defid: LocalDefIdMap<ReadSites>,"
        update = NEW_INSERT
        if check:
            rep += "\n" + RECORD.replace("sites_by_defid", "reference_sites")
            update += "\n" + UPDATE.replace("sites_by_defid", "reference_sites")
            dead = once(
                dead, REMOVE, REMOVE + "\n" + REMOVE.replace("sites_by_defid", "reference_sites")
            )
        dead = once(once(dead, RECORD, rep), UPDATE, update)
        sort = SINGLE_SORT.replace("@TYPE@", "OrderedReadSites" if inline else "Vec<_>")
        sort = sort.replace(
            "@ONE@", "OrderedReadSites::from_buf([*site])" if inline else "vec![*site]"
        )
        dead = once(dead, OLD_SORT, sort)
    elif inline:
        dead = once(dead, OLD_SORT, OLD_SORT.replace("Vec<_>", "OrderedReadSites"))
    if check:
        dead = once(dead, BIND, "        let sites_by_defid: LocalDefIdMap<OrderedReadSites> = self")
        dead = once(dead, SEAL, CHECKER + "\n" + SEAL)
    return {PASS: dead.encode(), QUERY: query.encode()}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def patch(source, after):
    lines = []
    for f in FILES:
        lines.extend(
            difflib.unified_diff(
                source[f].decode().splitlines(True),
                after[f].decode().splitlines(True),
                "a/" + f,
                "b/" + f,
            )
        )
    return "".join(lines).encode()


def identity(files):
    return {n: sha(v) for n, v in files.items()}


def lock(files, tree):
    builds = {}
    for key in NAMES:
        new = edit(files, key)
        builds[key] = dict(edited=identity(new), patch=sha(patch(files, new)), counted=key in TIMED)
    return dict(before=identity(files), base_tree=tree, builds=builds)


def load(directory):
    return {n: (Path(directory) / n).read_bytes() for n in FILES}


def read(p):
    return json.loads(p.read_bytes())
