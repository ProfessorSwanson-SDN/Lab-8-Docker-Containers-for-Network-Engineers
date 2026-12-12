# Lab 8 - Technical Validation Summary

## Successfully Validated

- Docker image built successfully.
- Existing Lab 6 webhooks migrated.
- Authenticated Ansible backup endpoint implemented.
- Ansible playbook syntax validation passed.
- Application runs as a non-root user.
- Persistent data and logging directories are writable.
- Health endpoint returned HTTP 200.
- Authenticated webhook returned HTTP 200.
- Unauthorized requests returned HTTP 401.
- Invalid backup targets returned HTTP 422.
- External joke API integration succeeded.
- Both Cisco sandbox devices were reachable over TCP port 22 from inside the container.

## Outstanding Limitation

Live configuration backups could not be completed
because SSH authentication failed.

The backup endpoint returned HTTP 502 and correctly
handled the underlying Ansible execution failure.

Device credentials and independently verified SSH
host identities could not be confirmed.

SSH host-key verification remains enabled.
No security controls were disabled to bypass the failure.
No simulated backups are represented as live device data.

## Conclusion

The containerized automation architecture was
successfully implemented and functionally validated.

Live configuration retrieval remains pending
successful device authentication.
