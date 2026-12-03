from typing import Any
import rustworkx as rx


def build_dependency_graph(
    nodes: list[str],
    edges: list[tuple[str, str, float]],
) -> tuple[rx.PyDiGraph, dict[str, int]]:
    """Construye un grafo dirigido en Rust con índice hash O(1) de nombre -> índice."""
    graph = rx.PyDiGraph()
    node_index: dict[str, int] = {}

    for node_id in nodes:
        if node_id not in node_index:
            node_index[node_id] = graph.add_node(node_id)

    for src, dst, weight in edges:
        if src not in node_index:
            node_index[src] = graph.add_node(src)
        if dst not in node_index:
            node_index[dst] = graph.add_node(dst)
        graph.add_edge(node_index[src], node_index[dst], weight)

    return graph, node_index


def shortest_path(
    graph: rx.PyDiGraph,
    node_index: dict[str, int],
    source: str,
    target: str,
) -> list[Any]:
    """Calcula la ruta más corta usando Dijkstra nativo en Rust."""
    if source not in node_index or target not in node_index:
        return []
    paths = rx.dijkstra_shortest_paths(
        graph,
        node_index[source],
        target=node_index[target],
        weight_fn=float,
    )
    if node_index[target] not in paths:
        return []
    return [graph[idx] for idx in paths[node_index[target]]]
