# Limitations and security

TULGA 0.1 is experimental. It is not a multi-tenant authorization boundary, an operating-system sandbox, a durable hosted service, or a guarantee that a model will satisfy a user's goal. The host must restrict and authorize tools, event sources, users, filesystem paths and service credentials.

Snapshots, history, artifacts and outputs can contain sensitive information. Snapshot files are not encrypted by the runtime. Redaction is best effort and is not a reason to publish operational traces. Use protected storage, access controls, retention and encryption appropriate to the deployment. Historical benchmark runners in the separate experiment repository contain public default test-account credentials; never use those defaults for production services. See [security remediation](operations/SECURITY_REMEDIATION.md).

Cancellation cannot reverse a completed side effect. A crash between an external action and persistence can leave its outcome uncertain; exactly-once external delivery is not guaranteed. Deadline checks do not guarantee cancellation of in-flight operations. Completion contracts do not replace semantic or independent verification.

Benchmark results are limited and sometimes confounded by different interfaces, tasks, budgets or evaluators. Evidence supports selected capabilities, not general efficiency or reliability superiority. Live multi-day project reporting, broad autonomous field selection and a production service are not demonstrated. Details and negative results are preserved in the research summary in the separate experiment repository.
