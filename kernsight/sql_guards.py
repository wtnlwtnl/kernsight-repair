"""Two localized experimental source changes for the exact historical SQLite trees."""

from __future__ import annotations

import difflib
import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Guard:
    file: str
    sha: str
    before: bytes
    after: bytes
    tests: tuple[str, ...]

    def apply(self, raw: bytes) -> bytes:
        if hashlib.sha256(raw).hexdigest() != self.sha or raw.count(self.before) != 1:
            raise ValueError("Unexpected SQLite file or ambiguous edit location")
        return raw.replace(self.before, self.after, 1)

    def patch(self, raw: bytes) -> str:
        edited = self.apply(raw)
        return "".join(
            difflib.unified_diff(
                raw.decode().splitlines(True),
                edited.decode().splitlines(True),
                "a/" + self.file,
                "b/" + self.file,
            )
        )


MINMAX = "minmax-b8ba2f"
LEFT = "leftjoin-view-198b3e"

EXIT = b"""int sqlite3WhereOrderByLimitOptLabel(WhereInfo *pWInfo){
  WhereLevel *pInner;
"""

# A plan ordered within each IN lookup need not be ordered over all lookups.
# Only reintroduce the early exit outside these plans and for MIN/MAX alone.
GUARDS = {
    MINMAX: Guard(
        "src/where.c",
        "cd956edf87720de4b91661711789ecfcae3842b0bb73608da085488452f26598",
        EXIT,
        EXIT
        + b"""  if( (pWInfo->wctrlFlags & (WHERE_ORDERBY_MIN|WHERE_ORDERBY_MAX))!=0
   && pWInfo->nOBSat>0 && pWInfo->nLevel>0
  ){
    int level;
    for(level=0; level<pWInfo->nLevel; level++){
      WhereLoop *loop = pWInfo->a[level].pWLoop;
      if( !loop || (loop->wsFlags & (WHERE_COLUMN_IN|WHERE_IN_ABLE))!=0 ){
        break;
      }
    }
    if( level==pWInfo->nLevel ) return pWInfo->iBreak;
  }
""",
        ("minmax*.test", "where*.test"),
    ),
    LEFT: Guard(
        "src/select.c",
        "842d31bd2644c5a95fc9600a258dea3fe8e18f3e1ec847fc5d02013ccaac78ef",
        b"""        if( pSubst->isOuterJoin ){
          memset(&ifNullRow, 0, sizeof(ifNullRow));""",
        b"""        if( pSubst->isOuterJoin
         && !(pCopy->op==TK_COLUMN && pCopy->iColumn<0
              && pCopy->iTable==pSubst->iNewTable)
        ){
          memset(&ifNullRow, 0, sizeof(ifNullRow));""",
        ("join*.test", "outerjoin*.test"),
    ),
}
