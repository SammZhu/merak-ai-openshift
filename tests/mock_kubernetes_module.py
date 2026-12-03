"""Test-only Ansible module copied into an isolated temporary collection.

No sockets, credentials or Kubernetes client. Refuses use without an explicit
temporary fixture path. Not part of the installation workflow.
"""
import json
import os
from pathlib import Path
from ansible.module_utils.basic import AnsibleModule

module = AnsibleModule(argument_spec={
    "api_version": {"type": "str"}, "kind": {"type": "str"},
    "name": {"type": "str"}, "namespace": {"type": "str"},
    "kubeconfig": {"type": "str"}, "context": {"type": "str"},
    "validate_certs": {"type": "bool"}, "state": {"type": "str"},
    "definition": {"type": "raw"}, "label_selectors": {"type": "list", "elements": "str"},
    "field_selectors": {"type": "list", "elements": "str"},
    "wait": {"type": "bool"}, "wait_condition": {"type": "dict"},
    "wait_timeout": {"type": "int"}, "pod": {"type": "str"},
    "container": {"type": "str"}, "command": {"type": "str"},
})
fixture = os.environ.get("MERAK_OFFLINE_FIXTURE")
if not fixture or "merak-api-test-" not in fixture:
    module.fail_json(msg="Offline test module; explicit temporary fixture required")
path = Path(fixture)
state = json.loads(path.read_text())
p = module.params
ns = p.get("namespace") or "merak-ai-agent"
name = p.get("name")
kind = p.get("kind")
csv = "merak-ai-agent.v0.3.0"


def obj(k, n, **fields):
    return {"kind": k, "metadata": {"name": n, "namespace": ns, "uid": "fake-" + n, "generation": 1}, **fields}


if p.get("command"):
    # A running container can precede the HTTP listener. Require the real Role
    # to observe and retry a failed health command, not accept rc != 0.
    count = state.get('_health_calls', 0) + 1
    state['_health_calls'] = count
    path.write_text(json.dumps(state))
    rc = 1 if count == 1 else 0
    module.exit_json(changed=False, rc=rc, return_code=rc, stdout="", stderr="")
if p.get("definition"):
    definitions = p["definition"]
    if not isinstance(definitions, list):
        definitions = [definitions]
    for value in definitions:
        key = value["kind"] + "/" + value["metadata"]["name"]
        if key not in state:
            value["metadata"].setdefault("uid", "fake-" + value["metadata"]["name"])
            state[key] = value
        else:
            state[key].setdefault("spec", {}).update(value.get("spec", {}))
    path.write_text(json.dumps(state))
    module.exit_json(changed=True, result=definitions[-1])

resources = []
if kind == "ClusterVersion":
    resources = [obj(kind, "version", status={"desired": {"version": "4.22.17"}})]
elif kind == "Namespace":
    if name == "kube-system":
        resources = [obj(kind, name)]
    elif kind + "/" + str(name) in state:
        resources = [state[kind + "/" + name]]
elif kind == "CatalogSource":
    resources = [obj(kind, name, status={"connectionState": {"lastObservedState": "READY"}})]
elif kind == "PackageManifest":
    resources = [obj(kind, name, status={"catalogSource": "certified-operators", "catalogSourceNamespace": "openshift-marketplace", "channels": [{"name": "alpha", "currentCSV": csv}]})]
elif kind == "StorageClass":
    resources = [{"metadata": {"name": "fake-default", "annotations": {"storageclass.kubernetes.io/is-default-class": "true"}}}]
elif kind in ["Subscription", "OperatorGroup"]:
    resources = [x for key, x in state.items() if key.startswith(kind + "/") and (not name or x["metadata"]["name"] == name)]
    if kind == "Subscription" and name and resources:
        resources[0]["status"] = {"installPlanRef": {"name": "fake-plan"}}
elif kind == "InstallPlan":
    resources = [obj(kind, "fake-plan", spec={"clusterServiceVersionNames": [csv], "approved": state.get("InstallPlan/fake-plan", {}).get("spec", {}).get("approved", False)})]
    resources[0]["metadata"].update({"resourceVersion": "1", "ownerReferences": [{"kind": "Subscription", "uid": "fake-merak-ai-agent"}]})
elif kind == "ClusterServiceVersion":
    resources = [obj(kind, name, status={"phase": "Succeeded"})]
elif kind == "MerakAIAgent":
    value = state.get(kind + "/" + str(name))
    if value:
        value["status"] = {"conditions": [{"type": "Deployed", "status": "True"}]}
        resources = [value]
elif kind == "Deployment" and name:
    resources = [obj(kind, name, status={"availableReplicas": 1, "observedGeneration": 1})]
    if name == "merak-operator-controller-manager":
        resources[0]["spec"] = {"template": {"spec": {"containers": [{
            "image": "registry.cn-beijing.aliyuncs.com/myspace01/merak-operator@sha256:727d74888e7b3074a4385264b29da34bd1c251aa95d6cd895d4c281247dc8b48",
            "env": [{"name": "WATCH_NAMESPACE", "value": ns}],
            "resources": {"limits": {"memory": "512Mi"}},
        }]}}}
elif kind == "StatefulSet" and name:
    resources = [obj(kind, name, status={"readyReplicas": 1})]
elif kind == "PersistentVolumeClaim" and name:
    resources = [obj(kind, name, status={"phase": "Bound"})]
elif kind == "Pod":
    resources = [obj(kind, "fake-backend", status={"phase": "Running"})]
elif kind == "Route":
    # No public Route in the install fixture, so no HTTP requests occur.
    resources = []
module.exit_json(changed=False, resources=resources, api_found=True)
