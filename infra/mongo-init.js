// Runs once, on first startup of an empty mongo_data volume.
// Creates the application database and its collections so the API has something
// to attach to on a cold start.
//
// Indexes are deliberately NOT defined here - app/db.py::_ensure_indexes owns
// them and runs on every boot, so it also covers databases that already exist.
// Declaring them in both places drifted: this file asked for { created_at: -1 }
// and the app for { created_at: 1 }, which Mongo happily built as two indexes.
const dbName = process.env.MONGO_INITDB_DATABASE || "credential_verification";
const appDb = db.getSiblingDB(dbName);

appDb.createCollection("analyses");
appDb.createCollection("documents");
appDb.createCollection("weight_profiles");

print(`initialised ${dbName}`);
