package main

import (
	"archive/tar"
	"bytes"
	"crypto/sha256"
	"fmt"
	"reflect"
	"strings"
	"testing"
)

const before = "on: push\njobs:\n  a:\n    timeout-minutes: 42\n    steps:\n    - run: test\n      name: check\n    - uses: x\n      timeout-minutes: 12\n"

var after = strings.Replace(strings.Replace(before, "name: check", "name: check\n      timeout-minutes: 5", 1), ": 12", ": 15", 1)

func only(s string) job { return parse([]byte(s))[sha256.Sum256([]byte("a"))] }

func TestChanges(t *testing.T) {
	a, b := only(before), only(after)
	if a.outer != 42 || len(a.stages) != 2 || !reflect.DeepEqual(changes(a, b), [][3]int{{0, 0, 5}, {1, 12, 15}}) ||
		!reflect.DeepEqual(changes(b, a), [][3]int{{0, 5, 0}, {1, 15, 12}}) {
		t.Fatal("bad changes")
	}
	for _, p := range [][2]string{
		{"run: test", "run: other"}, {"uses: x", "uses: y"}, {"uses: x", "uses: x\n      with: {timeout-minutes: 2}"},
		{"check", "revised"}, {": 42", ": 51"}, {": 15", ": '15'"}, {": 15", ": 42"}, {": 15", ": $limit"},
		{": 15", ": 0"}, {": 15", ": 500"}, {"run: test", "run: test\n      uses: x"}, {"run: test", "run: '  '"},
	} {
		if changes(a, only(strings.Replace(after, p[0], p[1], 1))) != nil {
			t.Errorf("accepted %q", p)
		}
	}
	rearranged := strings.Replace(after, "- run: test\n      name: check", "- name: check\n      run: test", 1)
	if !reflect.DeepEqual(changes(a, b), changes(a, only(rearranged))) {
		t.Error("order of map keys matters")
	}
	if changes(only(strings.Replace(before, "check", "true", 1)), only(strings.Replace(after, "check", "'true'", 1))) != nil {
		t.Error("scalar types erased")
	}
	for _, varied := range []string{"unchanged", "'unchanged'"} {
		x := only(strings.Replace(before, ": 12", ": unchanged", 1))
		y := only(strings.Replace(after, ": 15", ": "+varied, 1))
		if !reflect.DeepEqual(changes(x, y), [][3]int{{0, 0, 5}}) {
			t.Fatal("unchanged expression should be ignored")
		}
	}
}
func TestReject(t *testing.T) {
	for _, s := range []string{"", before + "---\ntrue", before + "      run: x\n      run: y", before + "      <<: {}", before + "      x: &a 1\n      y: *a", before + "      x: !custom y", before + "      ? [x]\n      : z"} {
		if parse([]byte(s)) != nil {
			t.Fatalf("accepted document %q", s)
		}
	}
}
func TestArchives(t *testing.T) {
	var stream bytes.Buffer
	w := tar.NewWriter(&stream)
	var hashes []string
	for _, file := range []string{before, after, "on: push"} {
		hash := fmt.Sprintf("%x", sha256.Sum256([]byte(file)))
		hashes = append(hashes, hash)
		check(w.WriteHeader(&tar.Header{Name: "workflows/" + hash, Mode: 0600, Size: int64(len(file))}))
		_, err := w.Write([]byte(file))
		check(err)
	}
	check(w.Close())
	r := &totals{Eligible: map[string]int{}, Edits: map[string]map[string]result{}}
	files := index(&stream, r)
	header := "repository,commit_hash,a,b,c,d,e,f,file_path,previous_file_path,file_hash,previous_file_hash,git_change_type,x,y,z,t\n"
	row := "repo,commit,a,b,c,d,e,f,.github/workflows/x.yml,.github/workflows/y.yaml," + hashes[1] + "," + hashes[0] + ",R,x,y,z,t\n"
	link(strings.NewReader(header+row+row+strings.Replace(row, ",R,", ",A,", 1)+strings.Replace(row, hashes[0], hashes[2], 1)), files, r)
	if r.Files != 3 || r.Keyword != 2 || r.Supported != 2 || r.Versions != 4 || r.Different != 2 || r.Paired != 1 || r.Eligible["repo"] != 1 || len(r.Edits["repo"]) != 1 {
		t.Fatal(r)
	}
}
