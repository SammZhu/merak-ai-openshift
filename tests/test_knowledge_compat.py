"""Protocol/security tests; actual inference and Merak integration require field tests."""
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid
import zipfile

import httpx
from fastapi.testclient import TestClient


class KnowledgeCompatTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {"DATA_DIR": self.temp.name, "MOI_KEY": "TEST_PIPELINE_ONLY", "EMBEDDING_API_KEY": "TEST_EMBEDDING_ONLY"})
        env.start()
        self.addCleanup(env.stop)
        self.module_name = "kb_compat_" + uuid.uuid4().hex
        spec = importlib.util.spec_from_file_location(self.module_name, Path(__file__).resolve().parents[1] / "lab/moi-compat/app.py")
        self.mod = importlib.util.module_from_spec(spec)
        sys.modules[self.module_name] = self.mod
        self.addCleanup(sys.modules.pop, self.module_name)
        spec.loader.exec_module(self.mod)
        self.client = TestClient(self.mod.app)
        self.addCleanup(self.client.close)
        self.headers = {"moi-key": "TEST_PIPELINE_ONLY"}
        self.payload = json.dumps({"steps": [{"node": n} for n in ["ParseNode", "ChunkNode", "EmbedNode"]]})

    def submit(self, name="runbook.md", raw=b"Aurora has a 37 minute recovery window.", headers=None):
        return self.client.post("/v1/genai/pipeline", headers=self.headers if headers is None else headers,
                                data={"payload": self.payload}, files={"files": (name, raw)})

    def test_no_unauthenticated_job_creation_or_artifact_read(self):
        self.assertEqual(self.submit(headers={}).status_code, 401)
        identifier = str(uuid.uuid4())
        self.assertEqual(self.client.get("/v1/genai/jobs/" + identifier).status_code, 401)
        self.assertEqual(self.client.get("/byoa/api/v1/explore/volumes/any/files/" + identifier + "/raws").status_code, 401)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    def test_reject_path_traversal_remote_fetch_and_unsupported_format(self):
        self.assertEqual(self.submit("../escape.md").status_code, 422)
        self.assertEqual(self.submit("archive.exe").status_code, 415)
        r = self.client.post("/v1/genai/pipeline", headers=self.headers, data={"payload": json.dumps({"file_urls": ["http://untrusted.invalid/"]})}, files={"files": ("a.md", b"x")})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    def test_real_text_extraction_zip_contract_and_separate_query_prefix(self):
        calls = []
        def upstream(request):
            payload = json.loads(request.content)
            calls.append(payload)
            return httpx.Response(200, json={"embeddings": [[0.25] * 768 for _ in payload["input"]], "prompt_eval_count": 9})
        original = httpx.AsyncClient
        with patch.object(self.mod.httpx, "AsyncClient", side_effect=lambda **kw: original(transport=httpx.MockTransport(upstream), **kw)):
            response = self.submit(raw="Aurora恢复窗口37分钟。".encode())
            self.assertEqual(response.status_code, 200)
            job = response.json()["data"]["job_id"]
            state = self.client.get("/v1/genai/jobs/" + job, headers=self.headers).json()["data"]
            self.assertEqual(state["status"], "completed")
            file_id = state["files"][0]["file_id"]
            archive = self.client.get("/byoa/api/v1/explore/volumes/any/files/" + file_id + "/raws", headers=self.headers)
            self.assertEqual(archive.status_code, 200)
            with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
                self.assertTrue(z.namelist()[0].endswith("_chunk_embedding.json"))
                document = json.loads(z.read(z.namelist()[0]))
            self.assertEqual(document["filename"], "runbook.md_chunk_embedding")
            self.assertEqual(document["blocks"][0]["content"], "Aurora恢复窗口37分钟。")
            self.assertEqual(len(document["blocks"][0]["embedding"]), 768)
            result = self.client.post("/v1/embeddings", headers={"Authorization": "Bearer TEST_EMBEDDING_ONLY"}, json={"model": "nomic-embed-text", "input": "Recovery window?"})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["usage"]["prompt_tokens"], 9)
        self.assertTrue(calls[0]["input"][0].startswith("search_document: "))
        self.assertEqual(calls[1]["input"], ["search_query: Recovery window?"])

    def test_inference_failure_is_failed_not_a_fake_success(self):
        original = httpx.AsyncClient
        with patch.object(self.mod.httpx, "AsyncClient", side_effect=lambda **kw: original(transport=httpx.MockTransport(lambda request: httpx.Response(503)), **kw)):
            response = self.submit()
        job = response.json()["data"]["job_id"]
        state = self.client.get("/v1/genai/jobs/" + job, headers=self.headers).json()["data"]
        self.assertEqual(state["status"], "failed")
        self.assertEqual(list(Path(self.temp.name).glob("*.zip")), [])
        self.assertNotIn("TEST_", json.dumps(state))

    def test_query_requires_credential_and_known_model(self):
        body = {"model": "nomic-embed-text", "input": "test"}
        self.assertEqual(self.client.post("/v1/embeddings", json=body).status_code, 401)
        body["model"] = "unknown"
        self.assertEqual(self.client.post("/v1/embeddings", json=body, headers={"Authorization": "Bearer TEST_EMBEDDING_ONLY"}).status_code, 404)

    def test_restart_marks_incomplete_jobs_failed_and_preserves_complete_jobs(self):
        for status in ["pending", "completed"]:
            job = str(uuid.uuid4())
            self.mod.save(job, {"status": status, "files": [{"file_status": status}]})
        self.mod.interrupted_jobs()
        states = [json.loads(p.read_text())["status"] for p in Path(self.temp.name).glob("*.json")]
        self.assertCountEqual(states, ["failed", "completed"])
