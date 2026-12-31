// Model adapter for fastygo/server: MODEL COLLECTION read|create|patch < record.json
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"

	"github.com/fastygo/server/pkg/entity"
)

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "usage: adapter MODEL COLLECTION read|create|patch")
		os.Exit(2)
	}
	src, err := os.ReadFile(os.Args[1])
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
	model, _, err := entity.NewGate().ParseAndValidate(src)
	if err != nil {
		fmt.Fprintln(os.Stderr, "model:", err)
		os.Exit(2)
	}
	name, mode := os.Args[2], os.Args[3]
	if _, ok := model.CollectionByName(name); !ok || (mode != "read" && mode != "create" && mode != "patch") {
		fmt.Fprintln(os.Stderr, "unknown collection or mode")
		os.Exit(2)
	}
	raw, err := io.ReadAll(os.Stdin)
	if err != nil {
		os.Exit(2)
	}
	parsed, err := entity.ParsePortableJSON(raw)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	data, ok := parsed.(map[string]any)
	if !ok {
		fmt.Fprintln(os.Stderr, "record must be an object")
		os.Exit(1)
	}
	out, err := model.ValidateRecordMode(name, data, entity.RecordMode(mode))
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(out); err != nil {
		os.Exit(2)
	}
}
