import os, tempfile, atexit
os.environ.setdefault("SECRET_KEY", "test-secret-not-real")
if os.environ.get("TEST_DATABASE_URL"):      # run the same suite against a hosted Postgres (e.g. Neon)
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    import pgserver
    _dir = tempfile.mkdtemp()
    _srv = pgserver.get_server(_dir)
    os.environ["DATABASE_URL"] = _srv.get_uri()
    atexit.register(lambda: _srv.cleanup())
