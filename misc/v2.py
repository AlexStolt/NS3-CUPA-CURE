import networkx as nx
import matplotlib.pyplot as plt
import math
import random
import itertools
import sys


G = nx.gnm_random_graph(n=100, m=5, seed=42)
n = G.number_of_nodes()

pseudo_edges = set(itertools.combinations(G.nodes, 2))


def build_graph(vertices, edges):

    # Create an empty graph
    G = nx.Graph()

    # Add vertices
    G.add_nodes_from(vertices)

    # Add edges
    G.add_edges_from(edges)

    return G


def log_iterated(n, j):
    x = n
    for _ in range(j):
        if x < 1:
            exit('\033[91mK value too large...\033[00m')
        x = math.log2(x)
    return x

def generate_random_set(p):
    return [v for v in G.nodes if random.random() < p]


# Estimate(OG, M)
def estimate(M, theta_c=1):

    theta = theta_c * math.ceil(math.log2(n))
    p_prime = sys.maxsize
    
    i = 0
    while 2**i <= 2**2.5 * math.sqrt(M):
        
        p_i = 1 / 2**i
        qi = 0

        for _ in range(theta):
            random_nodes = generate_random_set(p_i)
            if len(random_nodes) < 2:
                continue
    
            random_edges = list(itertools.combinations(random_nodes, 2))
            edge_exists = any(G.has_edge(u, v) for u, v in random_edges)
            
            if not edge_exists:
                for u, v in random_edges:
                    pseudo_edges.discard((u, v))
                    pseudo_edges.discard((v, u))
            
            qi = qi + int(edge_exists)
                
        qi = qi / theta

        if 1 - qi > 1 / 2:            
            return p_i / 2

        i = i + 1 

    return -1


# k-Estimate(OG)
def k_estimate(k, theta_c=1):
    for j in range(k - 1, -1, -1):
        M = log_iterated(n=n, j=j)**2
        p_prime = estimate(M, theta_c=theta_c)
        if p_prime != -1:
            return p_prime

    return -1


# Split(OG)
def split(p_prime, theta_c=1):

    theta = theta_c * math.ceil((1 / p_prime)**2 * math.log2(n))

    for _ in range(theta):
        random_nodes = generate_random_set(p_prime)
        if len(random_nodes) < 2:
            continue

        random_edges = list(itertools.combinations(random_nodes, 2))

        edge_exists = any(G.has_edge(u, v) for u, v in random_edges)
        
        
        if not edge_exists:
            for u, v in random_edges:
                pseudo_edges.discard((u, v))
                pseudo_edges.discard((v, u))

    V1 = []
    V2 = []
    for v, deg in build_graph(vertices=G.nodes, edges=pseudo_edges).degree():
        if deg >= (3 / p_prime):
            V1.append(v)
        else:
            V2.append(v)

    return V1, V2


# EstimateDegree(OG, u, M)
def estimate_degree(M, u, theta_c=1):
    
    theta = theta_c * math.ceil(math.log2(n))

    i = 0
    while 2**i <= 16 * M:
        
        p_u = 1 / 2**i
        qi = 0

        for _ in range(theta):
            random_nodes = generate_random_set(p_u)

            if u not in random_nodes: 
                random_nodes.append(u)
          
            if len(random_nodes) < 2:
                continue

            random_edges = list(itertools.combinations(random_nodes, 2))
            edge_exists = any(G.has_edge(j, k) for j, k in random_edges)
            
            if not edge_exists:
                for j, k in random_edges:
                    pseudo_edges.discard((j, k))
                    pseudo_edges.discard((k, j))
            
            qi = qi + int(edge_exists)
                
        qi = qi / theta

        if 1 - qi > 1 / math.e:
            return p_u / 2            

        i = i + 1

    return -1


# k-EstimateDegree(OG, u)
def k_estimate_degree(k, u, theta_c=1):
    for j in range(k - 1, -1, -1):
        M = log_iterated(n=n, j=j)**2
        p_prime = estimate_degree(M, u, theta_c=theta_c)
        if p_prime != -1:
            return p_prime

    return -1


# FindEdges(OG,V1(H))
def find_edges(V1, p_prime, theta_c=1):

    for u in V1:
        
        theta = theta_c * math.ceil((1 / p_prime[u]) * math.log2(n))
        
        for _ in range(theta):
            random_nodes = generate_random_set(p_prime[u])

            if u not in random_nodes: 
                random_nodes.append(u)
          
            if len(random_nodes) < 2:
                continue

            random_edges = list(itertools.combinations(random_nodes, 2))
            edge_exists = any(G.has_edge(j, k) for j, k in random_edges)
            
            if not edge_exists:
                for j, k in random_edges:
                    pseudo_edges.discard((j, k))
                    pseudo_edges.discard((k, j))


if __name__ == "__main__":
    print(f"Graph has {G.number_of_nodes()} nodes and {G.number_of_edges()} edges.")
    print("Edges:", list(G.edges()))

    k = 2
    print('Init:', len(pseudo_edges))
    p_prime = k_estimate(k=k, theta_c=1)

    print('After k-Estimate:', len(pseudo_edges))
    
    V1, V2 = split(p_prime, theta_c=1)
    print(V1)
    print(V2)
    print('After split:', len(pseudo_edges))
    
    p_prime = {key: -1 for key in V1}
    for u in V1:
        p_prime[u] = k_estimate_degree(k=k, u=u, theta_c=1)
    
    print('After k_estimate_degree:', len(pseudo_edges))

    find_edges(V1, p_prime, theta_c=1)
    print('After find_edges:', len(pseudo_edges))


    