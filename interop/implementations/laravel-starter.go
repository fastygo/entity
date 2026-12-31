// Model adapter for fastygo/laravel-starter: MODEL COLLECTION read|create|patch < record.json
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"

	"app/internal/entity"
)

func infra(format string, a ...any) {
	fmt.Fprintf(os.Stderr, format+"\n", a...)
	os.Exit(2)
}

func reject(err error) {
	fmt.Fprintln(os.Stderr, err)
	os.Exit(1)
}

func main() {
	if len(os.Args) != 4 {
		infra("usage: adapter MODEL COLLECTION read|create|patch")
	}
	src, err := os.ReadFile(os.Args[1])
	if err != nil {
		infra("%v", err)
	}
	loaded, err := entity.LoadModelJSON(src)
	if err != nil {
		infra("model: %v", err)
	}
	name, mode := os.Args[2], os.Args[3]
	var coll *entity.Collection
	for i := range loaded.Model.Collections {
		if loaded.Model.Collections[i].Name == name {
			coll = &loaded.Model.Collections[i]
		}
	}
	if coll == nil || (mode != "read" && mode != "create" && mode != "patch") {
		infra("unknown collection or mode")
	}
	raw, err := io.ReadAll(os.Stdin)
	if err != nil {
		infra("%v", err)
	}
	parsed, err := entity.ParsePortableJSON(raw)
	if err != nil {
		reject(err)
	}
	input, ok := parsed.(map[string]any)
	if !ok {
		reject(fmt.Errorf("record must be an object"))
	}
	wm := entity.WriteCreate
	if mode == "patch" {
		wm = entity.WritePatch
	}
	work := input
	if mode == "read" {
		work = map[string]any{}
		for k, v := range input {
			work[k] = v
		}
		id, has := work["id"]
		delete(work, "id")
		if !has {
			reject(fmt.Errorf("missing id"))
		}
		if err := checkID(loaded, coll, id); err != nil {
			reject(err)
		}
		if coll.Versioned {
			v, has := work["version"]
			delete(work, "version")
			n, ok := v.(int64)
			if !has || !ok || n <= 0 {
				reject(fmt.Errorf("invalid version"))
			}
		}
		if coll.Timestamps {
			for _, k := range []string{"createdAt", "updatedAt"} {
				v, has := work[k]
				delete(work, k)
				s, ok := v.(string)
				if !has || !ok {
					reject(fmt.Errorf("invalid %s", k))
				}
				if _, err := entity.ValidateScalarValue(&entity.Field{Name: k, Type: "timestamp"}, s); err != nil {
					reject(err)
				}
			}
		}
		for i := range coll.Fields {
			f := &coll.Fields[i]
			if _, ok := work[f.WireName()]; !ok {
				if _, ok := work[f.ColumnName()]; !ok {
					reject(fmt.Errorf("missing field: %s", f.WireName()))
				}
			}
		}
	}
	vw, err := entity.ValidateRecord(&loaded.Model, coll, work, wm)
	if err != nil {
		reject(err)
	}
	var out any = input
	if mode != "read" {
		res := map[string]any{}
		for i := range coll.Fields {
			f := &coll.Fields[i]
			wire := f.WireName()
			_, inWire := work[wire]
			_, inCol := work[f.ColumnName()]
			if mode == "patch" && !inWire && !inCol {
				continue
			}
			if f.Type == "manyToMany" {
				ids, ok := vw.Joins[entity.SnakeCase(f.Through)]
				if !ok {
					ids = []any{}
				}
				res[wire] = ids
				continue
			}
			v := vw.Columns[f.ColumnName()]
			switch f.Type {
			case "boolean":
				if n, ok := v.(int64); ok {
					v = n != 0
				}
			case "json":
				if s, ok := v.(string); ok {
					if p, err := entity.ParsePortableJSON([]byte(s)); err == nil {
						v = p
					}
				}
			}
			res[wire] = v
		}
		out = res
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(out); err != nil {
		infra("%v", err)
	}
}

func checkID(loaded *entity.LoadedModel, coll *entity.Collection, id any) error {
	if coll.IDStrategy == "integer" {
		n, ok := id.(int64)
		if !ok || n <= 0 {
			return fmt.Errorf("expected positive ID")
		}
		return nil
	}
	s, ok := id.(string)
	if !ok || !entity.IsValidULID(s) {
		return fmt.Errorf("invalid ULID id")
	}
	return nil
}
