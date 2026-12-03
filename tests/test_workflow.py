"""Offline contract tests. Never connect to a cluster or read real kubeconfig."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
ANSIBLE = ROOT / "ansible"


def run_playbook(path, *args, extra_env=None):
    env = os.environ.copy()
    env.update({
        "ANSIBLE_CONFIG": str(ANSIBLE / "ansible.cfg"),
        "ANSIBLE_LOCAL_TEMP": "/tmp/merak-offline-test-local",
        "ANSIBLE_REMOTE_TEMP": "/tmp/merak-offline-test-remote",
        "KUBECONFIG": "/nonexistent/merak-offline-test-kubeconfig",
        "ANSIBLE_NOCOLOR": "1",
    })
    env.update(extra_env or {})
    return subprocess.run(
        ["ansible-playbook", str(path), *args], cwd=ANSIBLE,
        env=env, capture_output=True, text=True, timeout=60,
    )


class WorkflowTests(unittest.TestCase):
    def test_knowledge_extension_refuses_foreign_scope_before_discovery(self):
        for name in ['knowledge-dependencies', 'configure-knowledge']:
            result = run_playbook(ANSIBLE / (name + '.yml'), '-e', json.dumps({
                'kb_allow_compat': True, 'kb_namespace': 'iss-merak',
                'kb_initial_root_password': 'TEST_ONLY',
                'merak_manual_state_dir': '/nonexistent/test-state',
            }))
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('TASK [Inspect existing namespace]', result.stdout)
            self.assertNotIn('TASK [Read only the separate namespace and current instance]', result.stdout)

    def test_all_entrypoints_parse_and_check_without_kubeconfig(self):
        for name in ["preflight", "operator", "install", "expose", "verify"]:
            with self.subTest(entry=name):
                p = ANSIBLE / (name + ".yml")
                result = run_playbook(p, "--syntax-check")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                result = run_playbook(p, "--check")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("CHECK MODE", result.stdout)
                self.assertIn("changed=0", result.stdout)

    def test_invalid_scope_version_and_unrendered_settings_are_refused(self):
        invalid = [
            {"merak_namespace": "openshift-operators"},
            {"merak_namespace": "default"},
            {"merak_namespace": "other/ns"},
            {"merak_csv": "merak-ai-agent.v0.1.0"},
            {"merak_app_config": {"MINIO_USE_SSL": "true"}},
            {"merak_approve_installplan": "false"},
        ]
        for settings in invalid:
            with self.subTest(settings=settings):
                result = run_playbook(ANSIBLE / "install.yml", "--check", "-e", json.dumps(settings))
                self.assertNotEqual(result.returncode, 0)

    def test_installplan_guard_refuses_foreign_or_expanded_plans(self):
        csv = "merak-ai-agent.v0.3.0"
        correct = {
            "metadata": {
                "namespace": "merak-ai-agent",
                "ownerReferences": [{"kind": "Subscription", "uid": "test-subscription-uid"}],
            },
            "spec": {"clusterServiceVersionNames": [csv]},
        }
        scenarios = [(correct, True)]
        for modify in [
            lambda p: p["metadata"].update(namespace="another-user"),
            lambda p: p["metadata"].update(ownerReferences=[]),
            lambda p: p["spec"].update(clusterServiceVersionNames=[csv, "unexpected.v1.0.0"]),
            lambda p: p["spec"].update(clusterServiceVersionNames=["merak-ai-agent.v9.9.9"]),
        ]:
            changed = json.loads(json.dumps(correct))
            modify(changed)
            scenarios.append((changed, False))
        with tempfile.TemporaryDirectory(prefix="merak-plan-test-") as tmp:
            path = Path(tmp) / "guard.yml"
            for plan, allowed in scenarios:
                play = [{
                    "hosts": "controller", "gather_facts": False,
                    "vars": {
                        "merak_namespace": "merak-ai-agent", "merak_csv": csv,
                        "merak_plan": {"resources": [plan]},
                        "merak_subscription_info": {"resources": [{"metadata": {"uid": "test-subscription-uid"}}]},
                    },
                    "tasks": [{"ansible.builtin.include_tasks": str(ANSIBLE / "roles/merak/tasks/plan-guard.yml")}],
                }]
                path.write_text(yaml.safe_dump(play))
                result = run_playbook(path)
                self.assertEqual(result.returncode == 0, allowed, result.stdout + result.stderr)

    def test_real_ansible_template_rendering_has_no_development_fallbacks(self):
        with tempfile.TemporaryDirectory(prefix="merak-template-test-") as tmp:
            tmp = Path(tmp)
            play = [{
                "hosts": "controller", "gather_facts": False,
                "vars_files": [str(ANSIBLE / "roles/merak/defaults/main.yml")],
                "vars": {
                    "merak_postgres_password": "TEST_ONLY_POSTGRES_VALUE",
                    "merak_redis_password": "TEST_ONLY_REDIS_VALUE",
                    "merak_jwt_secret": "TEST_ONLY_JWT_VALUE",
                    "merak_app_config": {"MINIO_KNOWLEDGE_BASE_BUCKET": "test-private-bucket"},
                },
                "tasks": [{
                    "ansible.builtin.template": {
                        "src": str(ANSIBLE / "roles/merak/templates" / (name + ".yml.j2")),
                        "dest": str(tmp / (name + ".yml")), "mode": "0600",
                    },
                } for name in ["operator", "instance", "route"]],
            }]
            path = tmp / "render.yml"
            path.write_text(yaml.safe_dump(play))
            result = run_playbook(path, '-e', json.dumps(play[0]['vars']))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            operator = list(yaml.safe_load_all((tmp / "operator.yml").read_text()))
            subscription = operator[-1]
            self.assertEqual(subscription["spec"]["installPlanApproval"], "Manual")
            self.assertEqual(subscription["spec"]["config"]["env"], [{"name": "WATCH_NAMESPACE", "value": "merak-ai-agent"}])
            self.assertEqual(operator[1]["spec"]["targetNamespaces"], ["merak-ai-agent"])
            instance = yaml.safe_load((tmp / "instance.yml").read_text())["spec"]
            self.assertEqual(instance["app"]["config"]["MINIO_ENDPOINT"], "localhost:9000")
            self.assertEqual(instance["app"]["config"]["MO_HOST"], "")
            self.assertEqual(instance["app"]["config"]["EMBEDDING_API_BASE"], "")
            self.assertEqual(instance["app"]["config"]["MINIO_KNOWLEDGE_BASE_BUCKET"], "test-private-bucket")
            self.assertEqual(instance["postgres"]["password"], "TEST_ONLY_POSTGRES_VALUE")
            for component in ["postgres", "redis", "backend", "scheduler", "web"]:
                self.assertRegex(instance[component]["image"]["tag"], r"@sha256:[0-9a-f]{64}$")
            route = yaml.safe_load((tmp / "route.yml").read_text())
            self.assertEqual(route["spec"]["to"]["name"], "merak-web")
            self.assertEqual(route["spec"]["tls"], {"termination": "edge", "insecureEdgeTerminationPolicy": "Redirect"})

    def test_docs_reference_real_files_and_entrypoints(self):
        for path in ROOT.rglob("*.md"):
            text = path.read_text()
            for target in re.findall(r"\]\(([^)]+)\)", text):
                if "://" in target or target.startswith("#"):
                    continue
                local = target.split("#", 1)[0]
                self.assertTrue((path.parent / local).exists(), f"Broken link in {path}: {target}")
            for entry in re.findall(r"ansible-playbook\s+([\w./-]+\.yml)", text):
                self.assertTrue((ANSIBLE / entry).exists(), f"Unknown entry in {path}: {entry}")
            for entry in re.findall(r"(?:-f\s+)(examples/manual/[\w.-]+\.yaml)", text):
                self.assertTrue((ROOT / entry).exists(), f"Unknown manual manifest in {path}: {entry}")

    def test_manual_path_is_standalone_and_matches_reviewed_settings(self):
        manual = ROOT / 'examples/manual'
        ns = yaml.safe_load((manual / 'namespace.yaml').read_text())
        group = yaml.safe_load((manual / 'operatorgroup.yaml').read_text())
        sub = yaml.safe_load((manual / 'subscription.yaml').read_text())
        template = yaml.safe_load((manual / 'instance-template.yaml').read_text())
        namespace = ns['metadata']['name']
        self.assertEqual(group['spec']['targetNamespaces'], [namespace])
        self.assertEqual(sub['metadata']['namespace'], namespace)
        self.assertEqual(sub['spec']['installPlanApproval'], 'Manual')
        self.assertEqual(sub['spec']['startingCSV'], 'merak-ai-agent.v0.3.0')
        self.assertEqual(sub['spec']['config']['env'], [{'name': 'WATCH_NAMESPACE', 'value': namespace}])
        self.assertEqual(sub['spec']['config']['resources']['limits']['memory'], '512Mi')
        self.assertNotEqual(ns['metadata']['labels']['app.kubernetes.io/managed-by'], 'merak-ai-openshift')
        params = {p['name']: p for p in template['parameters']}
        for name in ['POSTGRES_PASSWORD', 'REDIS_PASSWORD', 'JWT_SECRET']:
            self.assertNotIn('value', params[name])
            self.assertEqual(params[name]['generate'], 'expression')
        cr = template['objects'][0]
        self.assertEqual(cr['spec']['postgres']['password'], '${POSTGRES_PASSWORD}')
        self.assertEqual(cr['spec']['app']['secrets']['SECRET_KEY'], '${JWT_SECRET}')
        self.assertEqual(cr['spec']['app']['config']['MO_HOST'], '')
        self.assertEqual(cr['spec']['app']['config']['MINIO_ENDPOINT'], 'localhost:9000')
        for component in ['postgres', 'redis', 'backend', 'scheduler', 'web']:
            self.assertRegex(cr['spec'][component]['image']['tag'], r'@sha256:[0-9a-f]{64}$')
        guide = (ROOT / 'docs/installation.md').read_text()
        self.assertNotIn('ansible-playbook ', guide)
        self.assertIn('oc create route edge merak', guide)
        self.assertIn('set -o noclobber', guide)

    def test_native_install_and_retry_with_isolated_mock_api(self):
        with tempfile.TemporaryDirectory(prefix="merak-api-test-") as tmp:
            tmp = Path(tmp)
            collection = tmp / "collections/ansible_collections/kubernetes/core"
            modules = collection / "plugins/modules"
            modules.mkdir(parents=True)
            (collection / "meta").mkdir()
            (collection / "meta/runtime.yml").write_text(yaml.safe_dump({
                "action_groups": {"k8s": ["k8s", "k8s_info", "k8s_exec"]},
            }))
            source = (ROOT / "tests/mock_kubernetes_module.py").read_text()
            for name in ["k8s", "k8s_info", "k8s_exec"]:
                (modules / (name + ".py")).write_text(source)
            fixture = tmp / "api-state.json"
            fixture.write_text("{}")
            kubeconfig = tmp / "not-a-real-kubeconfig"
            kubeconfig.write_text("Offline fixture: not a credential or a valid kubeconfig")
            settings = {
                "merak_kubeconfig": str(kubeconfig), "merak_state_base": str(tmp / "state"),
                "merak_approve_installplan": True, "merak_wait_retries": 1, "merak_wait_delay": 0,
            }
            env = {"ANSIBLE_COLLECTIONS_PATH": str(tmp / "collections"), "MERAK_OFFLINE_FIXTURE": str(fixture)}
            result = run_playbook(ANSIBLE / "install.yml", "-e", json.dumps(settings), extra_env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            first = json.loads(fixture.read_text())
            first_password = first["MerakAIAgent/merak"]["spec"]["postgres"]["password"]
            self.assertTrue(first["InstallPlan/fake-plan"]["spec"]["approved"])
            self.assertGreaterEqual(first['_health_calls'], 2)
            self.assertNotIn("Route/merak", first)
            result = run_playbook(ANSIBLE / "install.yml", "-e", json.dumps(settings), extra_env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            second = json.loads(fixture.read_text())
            self.assertEqual(second["MerakAIAgent/merak"]["spec"]["postgres"]["password"], first_password)
            self.assertNotIn(first_password, result.stdout + result.stderr)
            # Losing ANY saved credential must stop rather than rotate DB or JWT secrets.
            (tmp / "state/fake-kube-system/merak-ai-agent/merak/jwt.secret").unlink()
            result = run_playbook(ANSIBLE / "install.yml", "-e", json.dumps(settings), extra_env=env)
            self.assertNotEqual(result.returncode, 0)
            after_failure = json.loads(fixture.read_text())
            self.assertEqual(after_failure["MerakAIAgent/merak"]["spec"], second["MerakAIAgent/merak"]["spec"])

    def test_yaml_loads_and_no_runtime_payloads_are_published(self):
        forbidden = ["BEGIN PRIVATE KEY", "BEGIN OPENSSH PRIVATE KEY"]
        for path in ROOT.rglob("*"):
            if not path.is_file() or any(part in [".git", ".venv", "__pycache__", ".ansible"] for part in path.parts):
                continue
            text = path.read_text()
            if path.suffix in [".yml", ".yaml"]:
                list(yaml.safe_load_all(text))
            if path != Path(__file__):
                for value in forbidden:
                    self.assertNotIn(value, text, f"Private/history payload in {path}")
                self.assertIsNone(re.search(r'cluster-[a-z0-9]+\.dyn\.redhatworkshops\.io', text), str(path))
                self.assertIsNone(re.search(r'ssh\.ocpv[0-9]+\.rhdp\.net', text), str(path))


if __name__ == "__main__":
    unittest.main()
