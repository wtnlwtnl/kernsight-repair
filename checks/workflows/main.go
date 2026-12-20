package main

import (
	"archive/tar"
	"bufio"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
)

const (
	archive  = "workflows.tar.gz"
	metadata = "workflows.csv.gz"
	maxFile  = 2 << 20
)

type totals struct {
	detail    io.Writer
	Go        string
	SHA256    map[string]string
	Files     int
	Keyword   int
	Supported int
	Versions  int
	Different int
	Paired    int
	Eligible  map[string]int
	Edits     map[string]map[string]result
}
type result struct {
	Outer int
	Steps [][3]int
}

func check(err error) {
	if err != nil {
		panic(err)
	}
}
func require(ok bool, msg string) {
	if !ok {
		panic(msg)
	}
}

// Read the fixed local archives without unpacking or interpreting names as paths.
func compressed(dir, name string, t *totals, consume func(io.Reader)) {
	file, err := os.Open(filepath.Join(dir, name))
	check(err)
	defer file.Close()
	h := sha256.New()
	gz, err := gzip.NewReader(io.TeeReader(bufio.NewReaderSize(file, 1<<18), h))
	check(err)
	consume(gz)
	_, err = io.Copy(io.Discard, gz)
	check(err)
	check(gz.Close())
	t.SHA256[name] = hex.EncodeToString(h.Sum(nil))
}
func blob(s string) (v token, ok bool) {
	if len(s) != 64 {
		return
	}
	_, err := hex.Decode(v[:], []byte(s))
	return v, err == nil && strings.ToLower(s) == s
}
func index(rd io.Reader, t *totals) map[token]workflow {
	files := make(map[token]workflow)
	tr := tar.NewReader(rd)
	var data bytes.Buffer
	for {
		h, err := tr.Next()
		if err == io.EOF {
			break
		}
		check(err)
		if h.Typeflag == tar.TypeDir {
			continue
		}
		digest, ok := blob(strings.TrimPrefix(h.Name, "workflows/"))
		require(h.Typeflag == tar.TypeReg && ok, "unrecognized workflow member")
		t.Files++
		if t.Files%250000 == 0 {
			fmt.Fprintln(os.Stderr, "files", t.Files, t.Keyword, t.Supported)
		}
		if h.Size > maxFile {
			continue
		}
		data.Reset()
		_, err = data.ReadFrom(tr)
		check(err)
		raw := data.Bytes()
		require(sha256.Sum256(raw) == digest, "member checksum mismatch")
		if !bytes.Contains(raw, []byte(key)) {
			continue
		}
		t.Keyword++
		_, repeat := files[digest]
		require(!repeat, "repeated candidate member")
		doc := parse(raw)
		if doc != nil {
			t.Supported++
		}
		files[digest] = doc
	}
	return files
}

var pathRE = regexp.MustCompile("(?i)^\\.github/workflows/[^/]+\\.ya?ml$")

func link(rd io.Reader, files map[token]workflow, t *totals) {
	seen := make(map[token]struct{})
	src := csv.NewReader(rd)
	src.ReuseRecord = true
	src.FieldsPerRecord = 17
	hdr, err := src.Read()
	check(err)
	for col, field := range map[int]string{0: "repository", 1: "commit_hash", 8: "file_path", 9: "previous_file_path", 10: "file_hash", 11: "previous_file_hash", 12: "git_change_type"} {
		require(strings.TrimPrefix(hdr[col], "\ufeff") == field, "unexpected CSV schema")
	}
	for {
		row, err := src.Read()
		if err == io.EOF {
			break
		}
		check(err)
		t.Versions++
		if t.Versions%1000000 == 0 {
			fmt.Fprintln(os.Stderr, "versions", t.Versions, t.Paired)
		}
		if row[12] != "M" && row[12] != "R" {
			continue
		}
		last, ok1 := blob(row[10])
		first, ok2 := blob(row[11])
		if !ok1 || !ok2 || first == last || !pathRE.MatchString(row[8]) || !pathRE.MatchString(row[9]) {
			continue
		}
		linkID := sha256.Sum256([]byte(strings.Join([]string{row[0], row[1], row[8], row[10], row[11]}, "\x00")))
		if _, duplicate := seen[linkID]; duplicate {
			continue
		}
		seen[linkID] = struct{}{}
		t.Different++
		left, right := files[first], files[last]
		if left == nil || right == nil {
			continue
		}
		t.Paired++
		var eligible map[token]int
		if t.detail != nil {
			eligible = make(map[token]int)
		}
		for k, a := range left {
			b, ok := right[k]
			if !ok || a.outer != b.outer {
				continue
			}
			repo := strings.Clone(row[0])
			t.Eligible[repo]++
			if eligible != nil {
				eligible[k] = a.outer
			}
			if diff := changes(a, b); len(diff) > 0 {
				id := hex.EncodeToString(linkID[:]) + "." + hex.EncodeToString(k[:])
				if t.Edits[repo] == nil {
					t.Edits[repo] = map[string]result{}
				}
				t.Edits[repo][id] = result{a.outer, diff}
			}
		}
		if eligible != nil {
			emitPair(t.detail, linkID, eligible)
		}
	}
}
func main() {
	if len(os.Args) != 3 && len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "usage: workflows INPUT_DIRECTORY OUTPUT.json [DETAIL]")
		os.Exit(2)
	}
	dir := os.Args[1]
	t := &totals{Go: runtime.Version(), SHA256: map[string]string{}, Eligible: map[string]int{}, Edits: map[string]map[string]result{}}
	if len(os.Args) == 4 {
		f, err := os.OpenFile(os.Args[3], os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		check(err)
		writer := bufio.NewWriter(f)
		t.detail = writer
		defer func() { check(writer.Flush()); check(f.Close()) }()
	}
	var files map[token]workflow
	compressed(dir, archive, t, func(r io.Reader) { files = index(r, t) })
	compressed(dir, metadata, t, func(r io.Reader) { link(r, files, t) })
	out, err := os.OpenFile(os.Args[2], os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	check(err)
	check(json.NewEncoder(out).Encode(t))
	check(out.Close())
	fmt.Fprintln(os.Stderr, "finished", t.Versions, "links,", len(t.Edits), "affected repositories")
}
