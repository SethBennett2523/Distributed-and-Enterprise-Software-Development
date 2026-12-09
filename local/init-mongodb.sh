#!/usr/bin/env bash
set -e

mongosh --host mongodb --quiet --file /dev/stdin <<'MONGOSH'
const database = db.getSiblingDB("DaESD");

for (const name of ["CustomerTracing", "IncidentManagement"]) {
  if (database.getCollectionInfos({ name, type: "collection" }).length === 0) {
    database.createCollection(name);
    print(`Created DaESD.${name}`);
  } else {
    print(`DaESD.${name} already exists`);
  }
}
MONGOSH
