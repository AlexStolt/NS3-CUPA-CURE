import networkx as nx
import matplotlib.pyplot as plt
import math
import random
import itertools
import sys


G = nx.gnm_random_graph(n=100, m=2, seed=42)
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



def draw_graph(G):
    """
    Draw the graph using matplotlib.
    """
    pos = nx.spring_layout(G, seed=42)  # layout for visualization
    nx.draw(G, pos, with_labels=True, node_color='lightgreen', edge_color='black', node_size=600)
    plt.title("Specific Graph: V={1..6}, E={(1,2),(1,3),(4,5)}")
    plt.show()


def generate_random_set(p, version=0):

    # This is according to the paper
    if not version:
        candidate_vertices = G.nodes
   
    # This is a simple optimization to avoid redundant checks
    else:
        candidate_vertices = list({v for edge in pseudo_edges for v in edge})

    return [v for v in candidate_vertices if random.random() < p]


# Step 1 - Estimate p*
def estimate_p(theta_c=1):

    theta = theta_c * math.ceil(math.log2(n))
    p_prime = sys.maxsize

    # for i = 0,..., int(logn)
    for i in range(math.floor(math.log2(n)) + 1):
       
        # pi = (2^i)/n 
        p_i = 2**i / n
        N_i = 0
        
        random_edges = []
        for _ in range(theta):
            
            random_nodes = generate_random_set(p_i)

            if len(random_nodes) < 2:
                edge_exists = False
            else:
                random_edges = list(itertools.combinations(random_nodes, 2))
                edge_exists = any(G.has_edge(u, v) for u, v in random_edges)

            if not edge_exists: 
                N_i = N_i + 1
                
                for u, v in random_edges:
                    pseudo_edges.discard((u, v))
                    pseudo_edges.discard((v, u))
                
        ratio = N_i / theta
        if ratio <= (5/8):
            p_prime = min(p_prime, p_i)

    return p_prime / 2


#  Step 2 - Low-degree edges
def low_degree_edges(p_prime, theta_c=1):

    theta = theta_c * math.ceil((1 / (p_prime**2)) * math.log2(n))

    # Θ((1/p'^2)log n) 
    for _ in range(theta):

        # Choose p' random set
        random_nodes = generate_random_set(p_prime)
        
        if len(random_nodes) < 2:
            continue
        
        random_edges = list(itertools.combinations(random_nodes, 2))
        edge_exists = any(G.has_edge(u, v) for u, v in random_edges)

        if not edge_exists:
            for u, v in random_edges:
                pseudo_edges.discard((u, v))
                pseudo_edges.discard((v, u))


# Step 3 - Degree estimation of high-degree vertices
def degree_estimation(p_prime, theta_c=1):

    theta = theta_c * math.ceil(math.log2(n))
    
    #  Build G' = (V , E')
    G_prime = build_graph(vertices=G.nodes, edges=pseudo_edges)
    
    # Step (a) - Divide V into two sets H and L 
    H = []
    for v, deg in G_prime.degree():
        if deg > (3 / p_prime):
            H.append(v)

    p = {key: -1 for key in H}

    # Step (b)
    for u in H:

        # for i = 0,..., int(logn)
        for i in range(math.floor(math.log2(n)) + 1):
        
            # pi = (2^i)/n 
            p_i = 2**i / n
            N_i = 0

            for _ in range(theta):
                # pi-random set
                random_nodes = generate_random_set(p_i)
                
                # {u} ∪ {pi-random set} 
                random_nodes.append(u)

                if len(random_nodes) < 2:
                    continue
                
                random_edges = list(itertools.combinations(random_nodes, 2))
                edge_exists = any(G.has_edge(i, j) for i, j in random_edges)
               
                if not edge_exists: 
                    N_i = N_i + 1
                    
                    for i, j in random_edges:
                        pseudo_edges.discard((i, j))
                        pseudo_edges.discard((j, i))

            # Step (c)
            ratio = N_i / theta
            if ratio >= (1/5) + (1/(2 * math.e)):
                p[u] = max(p_i, p[u])

    return H, p



def high_low_edges(H, p, theta_c=1):
    
    for u in H:
        if u not in p:
            continue
        
        theta = theta_c * math.ceil((1 / p[u]) * math.log2(n))
        for _ in range(theta):

            # pu-random set
            random_nodes = generate_random_set(p[u])
            
            # {u} ∪ {pu-random set} 
            random_nodes.append(u)
            
            if len(random_nodes) < 2:
                continue
            
            random_edges = list(itertools.combinations(random_nodes, 2))
            edge_exists = any(G.has_edge(i, j) for i, j in random_edges)

            if not edge_exists:
                for i, j in random_edges:
                    pseudo_edges.discard((i, j))
                    pseudo_edges.discard((j, i))


# Step 5 - Cleanup
def cleanup():

    remaining_nodes = list({v for edge in pseudo_edges for v in edge})
    remaining_pseudo_edges = list(itertools.combinations(remaining_nodes, 2))
    
    for pseudo_edge in remaining_pseudo_edges:
        u, v = pseudo_edge

        edge_exists = G.has_edge(u, v)

        if not edge_exists:
            pseudo_edges.discard((u, v))
            pseudo_edges.discard((v, u))

    
if __name__ == "__main__":
    print(f"Graph has {G.number_of_nodes()} nodes and {G.number_of_edges()} edges.")
    print("Edges:", list(G.edges()))

    print('Init:', len(pseudo_edges))

    # Step 1 - Estimate p*
    p_prime = estimate_p(theta_c=1)
    if p_prime <= 1:
        print('After Step 1:', len(pseudo_edges))

        # Step 2 - Low-degree edges
        low_degree_edges(p_prime, theta_c=1)

        print('After Step 2:', len(pseudo_edges))

        # Step 3 - Degree estimation of high-degree vertices
        H, p = degree_estimation(p_prime, theta_c=1)
        print('After Step 3:', len(pseudo_edges))
        
        # Step 4 - Edges between high-degree and low-degree vertices
        high_low_edges(H, p, theta_c=1)
        print('After Step 4:', len(pseudo_edges))

    # Step 5 - Cleanup
    cleanup()

    print('After Step 5: ', pseudo_edges)

    draw_graph(G)



