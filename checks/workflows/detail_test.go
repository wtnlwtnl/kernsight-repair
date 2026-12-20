package main

import (
	"bytes"
	"strings"
	"testing"
)

func TestSupport(t *testing.T) {
	var b bytes.Buffer
	var lo, hi token
	for i := range lo {
		lo[i] = 1
		hi[i] = 2
	}
	emitPair(&b, token{}, map[token]int{hi: 400, lo: 15})
	emitPair(&b, token{}, nil)
	id := strings.Repeat("0", 64)
	if b.String() != id+" 2 dc1f50d424cc546a4cda92cbdfa9678e98d0b715808aa37cf1e8697481d8ece8\n"+id+" 0 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855\n" {
		t.Fatal("unexpected job digest encoding")
	}
}
