"""Shared connection, with generous timeouts for a small, busy PC."""
from cassandra.cluster import EXEC_PROFILE_DEFAULT, Cluster, ExecutionProfile


def open_cluster():
    return Cluster(
        ["127.0.0.1"], port=9042, connect_timeout=30, control_connection_timeout=30,
        execution_profiles={EXEC_PROFILE_DEFAULT: ExecutionProfile(request_timeout=30)},
    )
