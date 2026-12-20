package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"fmt"
	"io"
	"sort"
)

// The optional audit stream never includes YAML or job names. A supported
// file pair with zero eligible jobs still contributes one record.
func emitPair(w io.Writer, link token, eligible map[token]int) {
	keys := make([]token, 0, len(eligible))
	for key := range eligible {
		keys = append(keys, key)
	}
	sort.Slice(keys, func(i, j int) bool { return bytes.Compare(keys[i][:], keys[j][:]) < 0 })
	h := sha256.New()
	for _, key := range keys {
		h.Write(key[:])
		check(binary.Write(h, binary.BigEndian, uint32(eligible[key])))
	}
	_, err := fmt.Fprintf(w, "%x %d %x\n", link, len(keys), h.Sum(nil))
	check(err)
}
