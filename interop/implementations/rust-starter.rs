//! Model adapter for fastyrusty/starter: MODEL COLLECTION read|create|patch < record.json
use std::io::{Read, Write};
use std::process::ExitCode;

use entity::model::snake_case;
use entity::{LoadedModel, WriteMode, validate_record, validate_scalar_value};
use serde_json::{Map, Value};

fn reject(msg: impl std::fmt::Display) -> ExitCode {
    eprintln!("{msg}");
    ExitCode::from(1)
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().collect();
    if args.len() != 4 {
        eprintln!("usage: adapter MODEL COLLECTION read|create|patch");
        return ExitCode::from(2);
    }
    let src = match std::fs::read_to_string(&args[1]) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(2);
        }
    };
    let loaded = match LoadedModel::from_json_str(&src) {
        Ok(m) => m,
        Err(e) => {
            eprintln!("model: {e}");
            return ExitCode::from(2);
        }
    };
    let (name, mode) = (args[2].as_str(), args[3].as_str());
    let Some(coll) = loaded.model.collections.iter().find(|c| c.name == name) else {
        eprintln!("unknown collection");
        return ExitCode::from(2);
    };
    if !["read", "create", "patch"].contains(&mode) {
        eprintln!("unknown mode");
        return ExitCode::from(2);
    }
    let mut raw = Vec::new();
    if std::io::stdin().read_to_end(&mut raw).is_err() {
        return ExitCode::from(2);
    }
    let Ok(text) = std::str::from_utf8(&raw) else {
        return reject("invalid UTF-8");
    };
    let parsed = match entity::parse_portable_json(text) {
        Ok(v) => v,
        Err(e) => return reject(e),
    };
    let Value::Object(input) = parsed else {
        return reject("record must be an object");
    };
    let mut work = input.clone();
    if mode == "read" {
        let Some(id) = work.remove("id") else {
            return reject("missing id");
        };
        if let Err(e) = entity::validate::validate_id(&coll.id_strategy, &id) {
            return reject(e);
        }
        if coll.versioned {
            match work.remove("version").as_ref().and_then(Value::as_i64) {
                Some(v) if v > 0 => {}
                _ => return reject("invalid version"),
            }
        }
        if coll.timestamps {
            for k in ["createdAt", "updatedAt"] {
                let Some(v) = work.remove(k) else {
                    return reject(format!("missing {k}"));
                };
                let f = entity::Field {
                    name: k.to_string(),
                    title: None,
                    field_type: "timestamp".into(),
                    required: false,
                    nullable: false,
                    unique: false,
                    default: None,
                    format: None,
                    min_length: None,
                    max_length: None,
                    minimum: None,
                    maximum: None,
                    precision: None,
                    scale: None,
                    currency: None,
                    currency_field: None,
                    options: None,
                    schema: None,
                    target: None,
                    foreign_key: None,
                    on_delete: None,
                    through: None,
                };
                if let Err(e) = validate_scalar_value(&f, &v) {
                    return reject(e);
                }
            }
        }
        for f in &coll.fields {
            if !work.contains_key(f.wire_name()) && !work.contains_key(&f.column_name()) {
                return reject(format!("missing field: {}", f.wire_name()));
            }
        }
    }
    let wm = if mode == "patch" { WriteMode::Patch } else { WriteMode::Create };
    let vw = match validate_record(&loaded.model, coll, &work, wm) {
        Ok(v) => v,
        Err(e) => return reject(e),
    };
    let out = if mode == "read" {
        Value::Object(input)
    } else {
        let mut res = Map::new();
        for f in &coll.fields {
            let wire = f.wire_name();
            let supplied = work.contains_key(wire) || work.contains_key(&f.column_name());
            if mode == "patch" && !supplied {
                continue;
            }
            if f.field_type == "manyToMany" {
                let through = snake_case(f.through.as_deref().unwrap_or(""));
                let ids = vw
                    .joins
                    .iter()
                    .find(|(t, _)| *t == through)
                    .map(|(_, ids)| Value::Array(ids.clone()))
                    .unwrap_or(Value::Array(vec![]));
                res.insert(wire.to_string(), ids);
                continue;
            }
            let mut v = vw
                .columns
                .iter()
                .find(|(c, _)| *c == f.column_name())
                .map(|(_, v)| v.clone())
                .unwrap_or(Value::Null);
            match f.field_type.as_str() {
                "boolean" => {
                    if let Some(n) = v.as_i64() {
                        v = Value::Bool(n != 0);
                    }
                }
                "json" => {
                    if let Some(s) = v.as_str() {
                        if let Ok(p) = entity::parse_portable_json(s) {
                            v = p;
                        }
                    }
                }
                _ => {}
            }
            res.insert(wire.to_string(), v);
        }
        Value::Object(res)
    };
    let mut stdout = std::io::stdout();
    let _ = writeln!(stdout, "{out}");
    ExitCode::SUCCESS
}
