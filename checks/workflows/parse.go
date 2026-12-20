// A second implementation of the primary structural comparison.
// Treat workflow syntax as untrusted data. Do not evaluate or print scripts.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"io"
	"regexp"
	"strconv"
	"strings"
	"unicode/utf8"

	"go.yaml.in/yaml/v3"
)

const key = "timeout-minutes"

var number = regexp.MustCompile("^[1-9][0-9]{0,8}$")

type node = yaml.Node
type token = [32]byte
type limit struct {
	minutes int // 0 absent, negative for an unsupported expression or value
	raw     token
}
type job struct {
	outer    int
	stages   []limit
	skeleton token
}
type workflow map[token]job

func valid(n *node, depth int) bool {
	if depth > 96 || n.Kind == yaml.AliasNode || !strings.HasPrefix(n.LongTag(), "tag:yaml.org,2002:") {
		return false
	}
	if n.Kind == yaml.MappingNode {
		seen := make(map[string]bool, len(n.Content)/2)
		for i := 0; i < len(n.Content); i += 2 {
			k := n.Content[i]
			if k.Kind != yaml.ScalarNode || k.Value == "<<" || seen[k.Value] {
				return false
			}
			seen[k.Value] = true
		}
	}
	for _, child := range n.Content {
		if !valid(child, depth+1) {
			return false
		}
	}
	return true
}
func field(n *node, name string) *node {
	if n != nil && n.Kind == yaml.MappingNode {
		for i := 0; i < len(n.Content); i += 2 {
			if n.Content[i].Value == name {
				return n.Content[i+1]
			}
		}
	}
	return nil
}
func literal(n *node) int {
	if n == nil || n.Kind != yaml.ScalarNode || n.ShortTag() != "!!int" || n.Style & ^yaml.TaggedStyle != 0 || !number.MatchString(n.Value) {
		return -1
	}
	v, _ := strconv.Atoi(n.Value)
	return v
}

// Compare explicit node types and literal scalar text. Serialize maps by
// sorted string key, preserving sequence order and all fields except limit
// nodes that are direct children of steps. The leading kind separates maps,
// sequences and scalars even when their encodings would otherwise coincide.
func canonical(n *node, omit map[*node]bool) any {
	switch n.Kind {
	case yaml.ScalarNode:
		return []any{"value", n.ShortTag(), n.Value}
	case yaml.SequenceNode:
		seq := make([]any, len(n.Content))
		for i, v := range n.Content {
			seq[i] = canonical(v, omit)
		}
		return []any{"list", seq}
	default:
		obj := make(map[string]any, len(n.Content)/2)
		for i := 0; i < len(n.Content); i += 2 {
			child := n.Content[i+1]
			if !omit[child] {
				obj[n.Content[i].Value] = canonical(child, omit)
			}
		}
		return []any{"object", obj}
	}
}
func fingerprint(n *node, omit map[*node]bool) token {
	data, err := json.Marshal(canonical(n, omit))
	if err != nil {
		panic("cannot encode workflow shape")
	}
	return sha256.Sum256(data)
}
func extract(n *node) (job, bool) {
	var j job
	j.outer = literal(field(n, key))
	steps := field(n, "steps")
	if j.outer <= 0 || steps == nil || steps.Kind != yaml.SequenceNode || len(steps.Content) == 0 {
		return j, false
	}
	omit := map[*node]bool{}
	for _, s := range steps.Content {
		run, uses := field(s, "run"), field(s, "uses")
		if (run == nil) == (uses == nil) {
			return j, false
		}
		if run == nil {
			run = uses
		}
		if run.Kind != yaml.ScalarNode || strings.TrimSpace(run.Value) == "" {
			return j, false
		}
		var l limit
		if timeout := field(s, key); timeout != nil {
			omit[timeout] = true
			if m := literal(timeout); m > 0 && m <= 360 {
				l.minutes = m
			} else {
				l = limit{-1, fingerprint(timeout, nil)}
			}
		}
		j.stages = append(j.stages, l)
	}
	j.skeleton = fingerprint(n, omit)
	return j, true
}
func parse(raw []byte) workflow {
	if !utf8.Valid(raw) {
		return nil
	}
	dec := yaml.NewDecoder(bytes.NewReader(raw))
	var doc node
	if dec.Decode(&doc) != nil || len(doc.Content) != 1 || dec.Decode(new(node)) != io.EOF {
		return nil
	}
	root := doc.Content[0]
	jobs := field(root, "jobs")
	if jobs == nil || jobs.Kind != yaml.MappingNode || field(root, "on") == nil || !valid(root, 0) {
		return nil
	}
	matched := workflow{}
	for i := 0; i < len(jobs.Content); i += 2 {
		n := jobs.Content[i]
		if v, ok := extract(jobs.Content[i+1]); ok {
			matched[sha256.Sum256([]byte(n.Value))] = v
		}
	}
	return matched
}

// An edit is isolated iff all changed limits are admissible and everything
// else in the job stays fixed. Return the zero-based index and the two values.
func changes(a, b job) [][3]int {
	if a.outer != b.outer || a.skeleton != b.skeleton || len(a.stages) != len(b.stages) {
		return nil
	}
	var rows [][3]int
	for i, left := range a.stages {
		right := b.stages[i]
		if left == right {
			continue
		}
		x, y := left.minutes, right.minutes
		if x < 0 || y < 0 || x >= a.outer || y >= a.outer {
			return nil
		}
		rows = append(rows, [3]int{i, x, y})
	}
	return rows
}
