# Security and credential handling

Do not post credentials, kubeconfig, API keys, full custom resources, Helm release Secrets, private state, or unreviewed logs in public issues or pull requests. Report product vulnerabilities through the vendor's supported security channel, not a public reproduction containing credentials.

This repository contains no live environment configuration. Do not copy files from a previous deployment into it. The examples are non-secret, and dependencies and product assets retain their own licenses.

The default manual guide processes an OpenShift Template ONCE into a private YAML outside the checkout, under a per-cluster UID/namespace/instance directory. Keep that exact file for the lifetime of the instance. The backup Ansible method instead maintains three credential files. Do not mix ownership or state between these methods.

Runtime credentials are generated on the user's controller, outside the checkout. Ansible uses `no_log` and disables instance diffs. This does not make the upstream product's secret storage safe for unrestricted readers: its CR spec/status can contain passwords and rendered manifests. Restrict RBAC accordingly.

OLM installs the upstream cluster-scoped CRD and RBAC. `WATCH_NAMESPACE` is a runtime watch restriction, not RBAC isolation. Check for competing controllers before installation. The base installer does not alter global catalog, pull-secret, default StorageClass, network policy or cluster certificates. The optional knowledge lab creates only namespace-local dependency workloads and an ingress NetworkPolicy, using an existing platform NooBaa provisioner.

The application is initially accessible only through a user-started, loopback-bound port-forward. Before manually creating a Route (or using the backup `expose.yml`), handle the vendor initial account. The Ansible path additionally requires explicit attestation that its password has changed. That flag is not a cryptographic check. The current workflow does not automate product password rotation. The manual guide documents the self-user API method tested on 0.3.0; the UI password-change flow has not been verified. If there is no confirmed supported rotation procedure, do not expose the application publicly.

TLS verification remains enabled. Install the organization's CA properly; do not bypass it. The workflow does not make object buckets public. Base installation does not submit model requests; optional chat validation uses the service explicitly configured by the user with synthetic prompts. Default external services are disabled/placeholders and are not a complete functional product configuration. The optional lab uses internal HTTP for NooBaa because the upstream Chart does not render its HTTPS switch; it is not an end-to-end TLS deployment. Its synthetic-data validation does not establish production file authorization or a complete download experience. Keep detailed field findings private and contact the vendor through its supported security channel.

Do not run simultaneous installs from multiple controllers. Preserve and securely back up the generated credentials. Existing installs with missing state are refused rather than silently rotated. Uninstall, destructive reset, database backup/restore and upgrades are intentionally not implemented.
