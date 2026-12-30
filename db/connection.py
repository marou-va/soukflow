"""Shared connection: one node or three, with the choices that let a node stop without stopping the shop."""
import socket
from concurrent.futures import ThreadPoolExecutor

from cassandra import ConsistencyLevel
from cassandra.cluster import EXEC_PROFILE_DEFAULT, Cluster, ExecutionProfile
from cassandra.connection import DefaultEndPoint, DefaultEndPointFactory
from cassandra.policies import ConstantReconnectionPolicy, ConstantSpeculativeExecutionPolicy, DCAwareRoundRobinPolicy, TokenAwarePolicy

# Address of each node inside Docker -> its port on this PC (see docker-compose.cluster.yml).
PORTS = {"10.77.0.11": 9042, "10.77.0.12": 9043, "10.77.0.13": 9044}


class LocalPorts(DefaultEndPointFactory):
    """The nodes announce their Docker address, which this PC cannot reach: use the published port."""
    def create(self, row):
        found = super().create(row)
        return DefaultEndPoint("127.0.0.1", PORTS.get(found.address, 9042))


def answers(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        return True
    except OSError:
        return False


def open_cluster(timeout=30):
    """Any node can introduce the others, so a stopped first node does not prevent the connection."""
    with ThreadPoolExecutor(3) as pool:
        ready = [p for p, ok in zip(PORTS.values(), pool.map(answers, PORTS.values())) if ok]
    profile = ExecutionProfile(
        load_balancing_policy=TokenAwarePolicy(DCAwareRoundRobinPolicy("dc1")),  # first a node that holds the data
        consistency_level=ConsistencyLevel.LOCAL_QUORUM,  # 2 copies of 3, or the only copy with one node
        speculative_execution_policy=ConstantSpeculativeExecutionPolicy(1.0, 1),  # no answer after 1 s: ask another node too
        request_timeout=timeout)
    return Cluster([DefaultEndPoint("127.0.0.1", p) for p in ready or [9042]], endpoint_factory=LocalPorts(), connect_timeout=10,
                   control_connection_timeout=10, reconnection_policy=ConstantReconnectionPolicy(2.0, None), execution_profiles={EXEC_PROFILE_DEFAULT: profile})
