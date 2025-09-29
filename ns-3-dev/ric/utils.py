import sys
import time
import json
import math
import random
import itertools
import networkx as nx
from enum import Enum
import threading, queue
import scipy.stats as stats
import matplotlib.pyplot as plt
from tqdm import tqdm 

from collections import Counter

class OPTIONS(Enum):
  
  V1 = 1 # Enables logic from https://www.sciencedirect.com/science/article/pii/S0022000007000724
  V2 = 2 # Enables logic from https://arxiv.org/abs/1803.10639
  
  V1_INTRA = 3 # Enables logic from https://www.sciencedirect.com/science/article/pii/S0022000007000724 without partitioning and inter-group
  V2_INTRA = 4 # Enables logic from https://arxiv.org/abs/1803.10639 without partitioning and inter-group
  
  RT = 5 # Enables CURE-RT

VERSION = OPTIONS.V1

l       = 0.001   # This should be the same value as in contrib/nr/model/nr-mac-scheduler-ofdma.cc:bernoulli_distribution()
N_DMRS  = 4
TBS     = 300

if TBS == 32:
  n_prb   = 4    
  E_S     = 7
elif TBS == 300:
  E_S     = 7
  n_prb   = 24 
else:
  exit('Invalid TBS...')


DISPLAY_PROGRESS_BAR = True

# Hidden terminals detected (Intra-group collision resolution)
HTD = 0


def calculate_k_type1(n:int, k_prime:int, delta:int):
  return 4 * n + 2 * k_prime + delta 


def calculate_k_type2(n:int, k_prime:int, delta:int):
  return 6 * n + k_prime + delta 


def get_dmrs_indices(k_prime:int, delta:int, callback):
  indices = []

  n = 0
  while True:
    k = callback(n, k_prime, delta)
    if k >= 12:
      break

    indices.append(k)

    n += 1

  return indices


# Helpers to track which edges have been sampled
G = nx.Graph()
pseudo_edges = None
malicious_ues = []

def build_graph(vertices, edges):

  # Create an empty graph
  G = nx.Graph()

  # Add vertices
  G.add_nodes_from(vertices)

  # Add edges
  G.add_edges_from(edges)

  return G


class Group:
  def __init__(self, prb_range=(0, 105)):
    self.ues = []
    self.subgroups = []
  
    self.prb_range = prb_range
    
    # These nodes were sampled this slot for testing
    self.sampled_nodes = None
    
    # While merging this UE might cooperate with another to create collisions
    self.test_ue = None 

    # Thread specific information
    self.random_nodes = queue.Queue()
    self.collision_status = queue.Queue()
    self.stop_event = threading.Event()

    self.collision_resolution_thread = None
    self.collision_resolution_thread_fresh = True 
    

    # For stochastic oracle
    self.mac_counter = 0
    self.mac_budget = -1
    
    self.rrc_counter = 0
    self.rrc_budget = -1


  def calculate_collision_detection_threshold(self, is_rrc=False):

    start, end = self.prb_range
    N_PRB = end - start + 1

    p_ra = lambda l: 1 - math.exp(-l)
    p_prb = p_ra(l) * (n_prb / N_PRB)
    p_dmrs = p_prb / N_DMRS

    # if self.sampled_nodes is None or is_rrc:
    N_UE = self.graph.number_of_nodes()
    # else:
    #   N_UE = len(self.sampled_nodes)
    
    p1 = N_UE * p_dmrs  * (1 - p_dmrs)**(N_UE - 1)
    p2 = math.exp(-N_UE * p_prb * E_S)
    ps = p1 * p2

    # STD
    gamma = 1 + ((n_prb - 1) / (N_PRB - 1))
    sigma = gamma * math.sqrt((ps * (1 - ps)) / (N_PRB * N_DMRS)) 

    # Compute alpha and beta 
    alpha = ((ps * (1 - ps)) / (sigma ** 2) - 1) * ps
    beta = (alpha / ps) * (1 - ps) 

    # Lower and Upper bound from Beta distribution
    return stats.beta.ppf(0.1, alpha, beta), stats.beta.ppf(0.95, alpha, beta)



  def generate_random_set(self, p):
    graph_edges = [edge for edge in pseudo_edges if all(vertex in self.graph.nodes for vertex in edge)]

    if not graph_edges:
      print(f'Stopping thread as no edges exist in {self.prb_range}: {self.graph.nodes}')
      self.stop_event.set()
      return []

    sampled_edges = [edge for edge in graph_edges if random.random() < p]
    sampled_vertices = list({vertex for edge in sampled_edges for vertex in edge})

    if self.test_ue is not None and self.test_ue not in sampled_vertices:
      if self.test_ue not in sampled_vertices:
        sampled_vertices.append(self.test_ue)

    return sampled_vertices


  def collision_resolution(self, VERSION):
    global pseudo_edges
    global HTD
    
    print(f'\033[95mStarted collision resolution in group {self.prb_range}\033[00m') 

    # Regenerate as at least an edge was not found
    if not pseudo_edges:
      print(f'Recreating Pseudo-Edges from {self.graph.nodes} as this group is malicious after cleanup...')
      pseudo_edges.update(set(itertools.combinations(self.graph.nodes, 2)))


    # Original group testing idea: https://www.sciencedirect.com/science/article/pii/S0022000007000724
    if VERSION == OPTIONS.V1 or VERSION == OPTIONS.V1_INTRA:
      p_prime = self.estimate_p(theta_c=1)
      if self.stop_event.is_set():
        self.stop_event.clear()  
        self.collision_resolution_thread = None
        self.random_nodes.put(list(self.graph.nodes))
        print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 

        return
      
      if p_prime <= 1:
        self.low_degree_edges(p_prime, theta_c=1)
        if self.stop_event.is_set():
          self.stop_event.clear()  
          self.collision_resolution_thread = None
          self.random_nodes.put(list(self.graph.nodes))
          print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 
          return


        H, p = self.degree_estimation(p_prime, theta_c=1)
        if self.stop_event.is_set():
          self.stop_event.clear()  
          self.collision_resolution_thread = None
          self.random_nodes.put(list(self.graph.nodes))
          print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 
          return

        self.high_low_edges(H, p, theta_c=1)
        if self.stop_event.is_set():
          self.stop_event.clear()  
          self.collision_resolution_thread = None
          self.random_nodes.put(list(self.graph.nodes))
          print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 

          return

    
      self.cleanup()
      if self.stop_event.is_set():
        self.stop_event.clear()  
        self.collision_resolution_thread = None
        self.random_nodes.put(list(self.graph.nodes))
        print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 

        return

    elif VERSION == OPTIONS.V2 or VERSION == OPTIONS.V2_INTRA:
      
      def log_star(n):
        count = 0
        while n > 1:
          n = math.log2(n)
          count = count + 1
        return count

      k = log_star(self.graph.number_of_nodes())

      p_prime = self.k_estimate(k=k, theta_c=1)
      if self.stop_event.is_set():
        self.stop_event.clear()  
        self.collision_resolution_thread = None
        self.random_nodes.put(list(self.graph.nodes))
        print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 

        return
      

      if p_prime > 0:
        V1, V2 = self.split_v1_v2(p_prime, theta_c=1)
        if self.stop_event.is_set():
          self.stop_event.clear()  
          self.collision_resolution_thread = None
          self.random_nodes.put(list(self.graph.nodes))
          print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 

          return

        print(f'V1: {V1}')
        print(f'V2: {V2}')

        p_prime = {key: -1 for key in V1}
        for u in V1:
          p_prime[u] = self.k_estimate_degree(k=k, u=u, theta_c=1)
          if self.stop_event.is_set():
            self.stop_event.clear()  
            self.collision_resolution_thread = None
            self.random_nodes.put(list(self.graph.nodes))
            print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 

            return
          

        self.find_edges(V1, p_prime, theta_c=1)
        if self.stop_event.is_set():
          self.stop_event.clear()  
          self.collision_resolution_thread = None
          self.random_nodes.put(list(self.graph.nodes))
          print(f'\033[95mGracefully stopped collision resolution thread for group {self.prb_range}\033[00m') 

          return
        
    else:
      print(f'Invalid Collision Resolution Version {VERSION}')
      exit(-1)

    print(self.graph.edges)
    # Remove malicious UE devices
    for pseudo_edge in pseudo_edges:
      v, u = pseudo_edge

      if v in self.graph.nodes and u in self.graph.nodes:
        self.remove_ue(v) # This also removes the pseudo-edges that contain this node 
        self.remove_ue(u) # This also removes the pseudo-edges that contain this node
        print(f'\033[92m✓ [Intra-group Collision Resolution] Removing UE {v} and {u} as they act malicious together...\033[00m')

        HTD = HTD + 2 # This MUST be multiplied to be the actual value  

    self.test_ue = None
    self.stop_event.clear()  
    self.collision_resolution_thread = None
    self.collision_resolution_thread_fresh = True 
    self.random_nodes.put(list(self.graph.nodes))
   
    if not len(self.ues):
      self.ues = ['-1']
    

    print(f'\033[95mFinished collision resolution for group {self.prb_range}\033[00m') 



  def log_iterated(self, j):
    x = self.graph.number_of_nodes()
    for _ in range(j):
      if x < 1:
        exit('\033[91mK value too large...\033[00m')
      x = math.log2(x)
    return x


  # Estimate(OG, M)
  def estimate(self, M, theta_c=1):

    theta = theta_c * math.ceil(math.log2(self.graph.number_of_nodes()))
    
    for i in self.progress_bar(range(math.ceil(math.log2((2**2.5) * math.sqrt(M))) + 1), DISPLAY_PROGRESS_BAR, desc=f"estimate{self.prb_range}"):
        
      p_i = 1 / 2**i
      qi = 0

      for _ in range(theta):
        
        while True:
          self.sampled_nodes = self.generate_random_set(p_i)
          if self.stop_event.is_set():
           return
          
          if len(self.sampled_nodes) < 2:
            continue

          break

        # Put directly to unblock MAC thread
        self.random_nodes.put(self.sampled_nodes)
        
        # Wait for the response
        while not self.collision_status.empty():
          self.collision_status.get_nowait()
   
        edge_exists = self.collision_status.get()
        
        # Gracefully exit thread as RRC split the groups
        if edge_exists < 0:
          print(f'[RRC] Gracefully terminating estimate_p() as the group {self.prb_range} can be split...')

          self.sampled_nodes = None
          return -1
        
        if not edge_exists:
          for u, v in list(itertools.combinations(self.sampled_nodes, 2)):
            pseudo_edges.discard((u, v))
            pseudo_edges.discard((v, u))
        
        self.sampled_nodes = None
        
        qi = qi + int(edge_exists)
              
      qi = qi / theta

      if 1 - qi > 1 / 2:            
        return p_i / 2

    return -1


  # k-Estimate(OG)
  def k_estimate(self, k, theta_c=1):
    for j in self.progress_bar(range(k - 1, -1, -1), DISPLAY_PROGRESS_BAR, desc=f"k_estimate{self.prb_range}"):    
      M = self.log_iterated(j=j)**2
      p_prime = self.estimate(M, theta_c=theta_c)
      
      if self.stop_event.is_set():
        return -1
      
      if p_prime != -1:
        return p_prime

    return -1


  # Split(OG)
  def split_v1_v2(self, p_prime, theta_c=1):
    
    theta = theta_c * math.ceil((1 / p_prime)**2 * math.log2(self.graph.number_of_nodes()))

    for _ in self.progress_bar(range(theta), DISPLAY_PROGRESS_BAR, desc=f"split_v1_v2{self.prb_range}"):

      while True:
        self.sampled_nodes = self.generate_random_set(p_prime)
        if self.stop_event.is_set():
          return [], [] 
        
        if len(self.sampled_nodes) < 2:
          continue

        break

      # Put directly to unblock MAC thread
      self.random_nodes.put(self.sampled_nodes)
      
      # Wait for the response
      while not self.collision_status.empty():
        self.collision_status.get_nowait()
  
      edge_exists = self.collision_status.get()
      
      # Gracefully exit thread as RRC split the groups
      if edge_exists < 0:
        print(f'[RRC] Gracefully terminating estimate_p() as the group {self.prb_range} can be split...')

        self.sampled_nodes = None
        return [], []
      
      if not edge_exists:
        for u, v in list(itertools.combinations(self.sampled_nodes, 2)):
          pseudo_edges.discard((u, v))
          pseudo_edges.discard((v, u))

    V1 = []
    V2 = []
    for v, deg in build_graph(vertices=self.graph.nodes, edges=pseudo_edges).degree():
      if deg >= (3 / p_prime):
        V1.append(v)
      else:
        V2.append(v)

    return V1, V2


  # EstimateDegree(OG, u, M)
  def estimate_degree(self, M, u, theta_c=1):
    
    theta = theta_c * math.ceil(math.log2(self.graph.number_of_nodes()))

    for i in self.progress_bar(range(math.ceil(math.log2(16 * M)) + 1), DISPLAY_PROGRESS_BAR, desc=f"estimate_degree{self.prb_range}"):
        
      p_u = 1 / 2**i
      qi = 0

      for _ in range(theta):
          
        while True:
          self.sampled_nodes = self.generate_random_set(p_u)
          if self.stop_event.is_set():
           return
          
          if len(self.sampled_nodes) < 2:
            continue

          break

        # Put directly to unblock MAC thread
        self.random_nodes.put(self.sampled_nodes)
        
        # Wait for the response
        while not self.collision_status.empty():
          self.collision_status.get_nowait()
    
        edge_exists = self.collision_status.get()

        # Gracefully exit thread as RRC split the groups
        if edge_exists < 0:
          print(f'[RRC] Gracefully terminating estimate_p() as the group {self.prb_range} can be split...')

          self.sampled_nodes = None
          return -1

        if not edge_exists:
          for j, k in list(itertools.combinations(self.sampled_nodes, 2)):
            pseudo_edges.discard((j, k))
            pseudo_edges.discard((k, j))
      
          qi = qi + int(edge_exists)
              
      qi = qi / theta

      if 1 - qi > 1 / math.e:
        return p_u / 2            

    return -1



  # k-EstimateDegree(OG, u)
  def k_estimate_degree(self, k, u, theta_c=1):
    for j in self.progress_bar(range(k - 1, -1, -1), DISPLAY_PROGRESS_BAR, desc=f"k_estimate_degree{self.prb_range}"):
      M = self.log_iterated(j=j)**2
      p_prime = self.estimate_degree(M, u, theta_c=theta_c)
      if p_prime != -1:
        return p_prime

    return -1
  


  # FindEdges(OG,V1(H))
  def find_edges(self, V1, p_prime, theta_c=1):

    for u in self.progress_bar(V1, DISPLAY_PROGRESS_BAR, desc=f"find_edges{self.prb_range}"):

      theta = theta_c * math.ceil((1 / p_prime[u]) * math.log2(self.graph.number_of_nodes()))
      
      for _ in range(theta):
        
        while True:
          self.sampled_nodes = self.generate_random_set(p_prime[u])
          if self.stop_event.is_set():
           return
          
          if u not in self.sampled_nodes: 
            self.sampled_nodes.append(u)
          
          if len(self.sampled_nodes) < 2:
            continue

          break

        # Put directly to unblock MAC thread
        self.random_nodes.put(self.sampled_nodes)
        
        # Wait for the response
        while not self.collision_status.empty():
          self.collision_status.get_nowait()
    
        edge_exists = self.collision_status.get()

        # Gracefully exit thread as RRC split the groups
        if edge_exists < 0:
          print(f'[RRC] Gracefully terminating estimate_p() as the group {self.prb_range} can be split...')

          self.sampled_nodes = None
          return -1
           
        if not edge_exists:
          for j, k in list(itertools.combinations(self.sampled_nodes, 2)):
            pseudo_edges.discard((j, k))
            pseudo_edges.discard((k, j))


  ################################################################################
  ################################################################################


  def progress_bar(self, iterable, display_progress_bar=False, **kwargs):
    return tqdm(iterable, **kwargs) if display_progress_bar else iterable


  # Step 1 - Estimate p*
  def estimate_p(self, theta_c=1):
    global pseudo_edges

    theta = theta_c * math.ceil(math.log2(self.graph.number_of_nodes()))
    p_prime = sys.maxsize


    # for i = 0,..., int(logn)
    for i in self.progress_bar(range(math.floor(math.log2(self.graph.number_of_nodes())) + 1), DISPLAY_PROGRESS_BAR, desc=f"estimate_p{self.prb_range}"):
       
      # pi = (2^i)/n 
      p_i = 2**i / self.graph.number_of_nodes()
      N_i = 0
      
      for _ in range(theta):

        while True:
          self.sampled_nodes = self.generate_random_set(p_i)
          if self.stop_event.is_set():
            return
          
          if len(self.sampled_nodes) < 2:
            continue

          break

        # Put directly to unblock MAC thread
        self.random_nodes.put(self.sampled_nodes)
        
        # Wait for the response
        while not self.collision_status.empty():
          self.collision_status.get_nowait()
   
        edge_exists = self.collision_status.get()

        # Gracefully exit thread as RRC split the groups
        if edge_exists < 0:
          print(f'[RRC] Gracefully terminating estimate_p() as the group {self.prb_range} can be split...')

          self.sampled_nodes = None
          return -1
        

        if not edge_exists: 
          N_i = N_i + 1

          for u, v in list(itertools.combinations(self.sampled_nodes, 2)):
            pseudo_edges.discard((u, v))
            pseudo_edges.discard((v, u))

        self.sampled_nodes = None

      ratio = N_i / theta
      if ratio <= (5/8):
        p_prime = min(p_prime, p_i)

    return p_prime / 2


  #  Step 2 - Low-degree edges
  def low_degree_edges(self, p_prime, theta_c=1):

    theta = theta_c * math.ceil((1 / (p_prime**2)) * math.log2(self.graph.number_of_nodes()))

    # Θ((1/p'^2)log n) 
    for _ in self.progress_bar(range(theta), DISPLAY_PROGRESS_BAR, desc=f"low_degree_edges{self.prb_range}"):

      # Choose p' random 
      while True:
        self.sampled_nodes = self.generate_random_set(p_prime)
        if self.stop_event.is_set():
          return
        
        if len(self.sampled_nodes) < 2:
          continue
        
        break

      # Put directly to unblock MAC thread
      self.random_nodes.put(self.sampled_nodes)
      
      # Wait for the response
      while not self.collision_status.empty():
        self.collision_status.get_nowait()
  
      edge_exists = self.collision_status.get()
      
      # Gracefully exit thread as RRC split the groups
      if edge_exists < 0:
        print(f'[RRC] Gracefully terminating low_degree_edges() as the group {self.prb_range} can be split...')

        self.sampled_nodes = None
        return -1

      if not edge_exists:
        for u, v in list(itertools.combinations(self.sampled_nodes, 2)):
          pseudo_edges.discard((u, v))
          pseudo_edges.discard((v, u))

      self.sampled_nodes = None


  # Step 3 - Degree estimation of high-degree vertices
  def degree_estimation(self, p_prime, theta_c=1):
    

    theta = theta_c * math.ceil(math.log2(self.graph.number_of_nodes()))
    
    #  Build G' = (V , E')
    G_prime = build_graph(vertices=self.graph.nodes, edges=pseudo_edges)
    
    # Step (a) - Divide V into two sets H and L 
    H = []
    for v, deg in G_prime.degree():
      if deg > (3 / p_prime):
        H.append(v)

    p = {key: -1 for key in H}

    # Step (b)
    for u in self.progress_bar(H, DISPLAY_PROGRESS_BAR, desc=f"degree_estimation{self.prb_range}"):

      # for i = 0,..., int(logn)
      for i in range(math.floor(math.log2(self.graph.number_of_nodes())) + 1):
      
        # pi = (2^i)/n 
        p_i = 2**i / self.graph.number_of_nodes()
        N_i = 0

        for _ in range(theta):

          # pi-random set 
          while True:
            self.sampled_nodes = self.generate_random_set(p_i)
            if self.stop_event.is_set():
              return
            
            # {u} ∪ {pi-random set} 
            self.sampled_nodes.append(u)
            
            if len(self.sampled_nodes) < 2:
              continue
            
            break

          # Put directly to unblock MAC thread
          self.random_nodes.put(self.sampled_nodes)
          
          # Wait for the response
          while not self.collision_status.empty():
            self.collision_status.get_nowait()
      
          edge_exists = self.collision_status.get()

          # Gracefully exit thread as RRC split the groups
          if edge_exists < 0:
            print(f'[RRC] Gracefully terminating degree_estimation() as the group {self.prb_range} can be split...')
            
            self.sampled_nodes = None
            return -1


          if not edge_exists: 
            N_i = N_i + 1

            for i, j in list(itertools.combinations(self.sampled_nodes, 2)):
              pseudo_edges.discard((i, j))
              pseudo_edges.discard((j, i))

          self.sampled_nodes = None
        
        # Step (c)
        ratio = N_i / theta
        if ratio >= (1/5) + (1/(2 * math.e)):
          p[u] = max(p_i, p[u])

    return H, p


  # Step 4 - Edges between high-degree and low-degree vertices
  def high_low_edges(self, H, p, theta_c=1):
    
    print(f'[{self.prb_range}] Started high_low_edges() -> {len(pseudo_edges)}')
    
    for u in self.progress_bar(H, DISPLAY_PROGRESS_BAR, desc=f"high_low_edges{self.prb_range}"):
      if u not in p:
        continue
      
      theta = theta_c * math.ceil((1 / p[u]) * math.log2(self.graph.number_of_nodes()))
      for _ in range(theta):

        # pu-random set
        while True:
          self.sampled_nodes = self.generate_random_set(p[u])
          if self.stop_event.is_set():
            return
          
          # {u} ∪ {pu-random set} 
          self.sampled_nodes.append(u)
          
          if len(self.sampled_nodes) < 2:
            continue
          
          break

        # Put directly to unblock MAC thread
        self.random_nodes.put(self.sampled_nodes)
        
        # Wait for the response
        while not self.collision_status.empty():
          self.collision_status.get_nowait()
    
        edge_exists = self.collision_status.get()
        
        # Gracefully exit thread as RRC split the groups
        if edge_exists < 0:
          print(f'[RRC] Gracefully terminating high_low_edges() as the group {self.prb_range} can be split...')
          
          self.sampled_nodes = None
          return -1
        

        if not edge_exists:
          for i, j in list(itertools.combinations(self.sampled_nodes, 2)):
            pseudo_edges.discard((i, j))
            pseudo_edges.discard((j, i))
        
        self.sampled_nodes = None


  # Step 5 - Cleanup
  def cleanup(self):
    remaining_nodes = list({vertex for edge in pseudo_edges for vertex in edge})
    remaining_pseudo_edges = list(itertools.combinations(remaining_nodes, 2))
    
    self.sampled_nodes = None
    for pseudo_edge in self.progress_bar(remaining_pseudo_edges, DISPLAY_PROGRESS_BAR, desc=f"cleanup{self.prb_range}"):
      v, u = pseudo_edge
      if v not in self.graph.nodes or u not in self.graph.nodes:
        continue

      self.sampled_nodes = list(pseudo_edge)

      # Put directly to unblock MAC thread      
      self.random_nodes.put(self.sampled_nodes)
      
      # Wait for the response
      while not self.collision_status.empty():
        self.collision_status.get_nowait()
  
      edge_exists = self.collision_status.get()

      # Gracefully exit thread as RRC split the groups
      if edge_exists < 0:
        print(f'[RRC] Gracefully terminating cleanup() as the group {self.prb_range} can be split...')
        
        self.sampled_nodes = None
        return -1

      if not edge_exists:
        for i, j in list(itertools.combinations(self.sampled_nodes, 2)):
          pseudo_edges.discard((i, j))
          pseudo_edges.discard((j, i))
    
      self.sampled_nodes = None
   

  def add_ue(self, ue):
    global G, pseudo_edges

    if ue not in self.ues:
      self.ues.append(ue)

    # Rebuild the local graph
    self.rebuild_graph()

    # Global graph
    G.add_node(ue)
    pseudo_edges = set(itertools.combinations(G.nodes, 2))


  def remove_ue(self, ue):
    global G, pseudo_edges, malicious_ues

    # Remove from this group's UE list
    if ue in self.ues:
      self.ues.remove(ue)    
    
    self.rebuild_graph()

    G.remove_node(ue)
    pseudo_edges = {edge for edge in pseudo_edges if ue not in edge}

    # To measure False-Positives and False-Negatives
    malicious_ues.append(ue)


  def rebuild_graph(self): 
    self.graph = nx.Graph()
    
    for ue in self.ues:
      self.graph.add_node(ue)
    
    for subgroup in self.subgroups:
      subgroup.rebuild_graph()


  def split(self, n):
    if n <= 0:
      raise ValueError("Number of subgroups must be positive.")
    if self.subgroups:
      raise Exception("Group has already been split.")
    if not self.ues:
      raise ValueError("No UEs to split.")

    start, end = self.prb_range
    total_prbs = end - start + 1
    if n > total_prbs:
      raise ValueError(f"Cannot split PRB range {self.prb_range} into {n} parts — not enough PRBs.")

    
    # Evenly distribute UE devices across groups (CURE)
    if VERSION != OPTIONS.RT: 
      # As the malicious are predetermined patters shuffle to separate (example if you dont suffle 1-3 and 5-7 always end up on the same group)  
      random.shuffle(self.ues) 
    
      # Distribute UEs evenly
      ue_splits = [[] for _ in range(n)]
      for i, ue in enumerate(self.ues):
        ue_splits[i % n].append(ue)
    
    # Distribute one UE to each group except the last (CURE-RT)
    else:
      random.shuffle(self.ues) 

      ue_splits = [[] for _ in range(n)]
      for i in range(n-1):
        ue_splits[i].append(self.ues[i])

      # All remaining UEs go into the last group
      ue_splits[n-1].extend(self.ues[n-1:])
    
    # Recalibrate PRB ranges to fit within the parent's range
    base = total_prbs // n
    remainder = total_prbs % n

    prb_ranges = []
    current = start
    for i in range(n):
      extra = 1 if i < remainder else 0
      next_end = current + base + extra - 1
      prb_ranges.append((current, next_end))
      current = next_end + 1

    # Create subgroups
    for i in range(n):
      subgroup = Group(prb_range=prb_ranges[i])
      subgroup.ues = ue_splits[i]
      self.subgroups.append(subgroup)

    self.ues = []
    
    # Rebuild the graph
    self.rebuild_graph()


  def prune_empty_groups(self):
    # First prune recursively
    for sg in self.subgroups:
        sg.prune_empty_groups()

    # Collapse children with the same range as their parent
    new_subgroups = []
    for subgroup in self.subgroups:
      if subgroup.prb_range == self.prb_range:
        self.ues.extend(subgroup.ues)
        self.test_ue = subgroup.test_ue or self.test_ue
        self.subgroups.extend(subgroup.subgroups)
      else:
        new_subgroups.append(subgroup)
    self.subgroups = new_subgroups

    # Deduplicate siblings
    prb_map = {}
    merged_subgroups = []
    for sg in self.subgroups:
      if sg.prb_range in prb_map:
        existing = prb_map[sg.prb_range]
        existing.ues.extend(sg.ues)
        if sg.test_ue is not None:
          existing.test_ue = sg.test_ue
        existing.subgroups.extend(sg.subgroups)
      else:
        prb_map[sg.prb_range] = sg
        merged_subgroups.append(sg)

    # Collapse container nodes
    collapsed_subgroups = []
    for sg in merged_subgroups:
      if not sg.ues and sg.subgroups:
        collapsed_subgroups.extend(sg.subgroups)  # promote children
      else:
        collapsed_subgroups.append(sg)

    # Final prune: drop empty subgroups at this level
    self.subgroups = [
      sg for sg in collapsed_subgroups
      if (sg.ues and len(sg.ues) > 0) or (sg.subgroups and len(sg.subgroups) > 0)
    ]

    # 🔑 prune again on modified children
    for sg in self.subgroups:
      sg.prune_empty_groups()

    self.rebuild_graph()


  # Merges a UE at a time from neighbor to group
  def merge_neighbor_ue(self, neighbor):
    
    ue = None
    
    self.mac_counter = 0
    self.mac_budget = -1
    
    neighbor.mac_counter = 0
    neighbor.mac_budget = -1

    if neighbor.ues:

      # Remove the UE from the neighbor and rebuild the local graph
      ue = neighbor.ues.pop(0)        
      neighbor.rebuild_graph()
      
      # Append the UE and rebuild the local graph
      if ue != '-1':
        self.ues.append(ue)
        self.rebuild_graph()
      else:
        ue = None

    # If neighbor has no UEs left merge ranges
    neighbor_merged_completely = False
    if not neighbor.ues:
      if VERSION != OPTIONS.RT:
        start = min(self.prb_range[0], neighbor.prb_range[0])
        end   = max(self.prb_range[1], neighbor.prb_range[1])
        self.prb_range = (start, end)
        neighbor_merged_completely = True
    
    return neighbor_merged_completely, ue
  

  def find_group_by_prb_range(self, target_range):
    if self.prb_range == target_range:
      return self
    for subgroup in self.subgroups:
      result = subgroup.find_group_by_prb_range(target_range)
      if result:
        return result
    return None


  def find_leaf_neighbors(self, target_range):
    # Collect all leaf groups
    leaves = []

    def collect(group):
      if group.subgroups:
        for sg in group.subgroups:
          collect(sg)
      else:
        leaves.append(group)
    
    collect(self)

    # Find target in the leaf list
    for index, leaf in enumerate(leaves):
      if leaf.prb_range == target_range:
        higher = leaves[index - 1] if index > 0 else None
        lower = leaves[index + 1] if index < len(leaves) - 1 else None
        return (leaf, lower, higher)

    return (None, None, None)


  def find_quarantine_group(self):
    # Collect all leaf groups
    leaves = []

    def collect(group):
        if group.subgroups:
            for sg in group.subgroups:
                collect(sg)
        else:
            leaves.append(group)
    
    collect(self)

    if not leaves:
        return None, None

    # Sort leaves by PRB start so they are in order
    leaves.sort(key=lambda g: g.prb_range[0])

    # Rightmost = last one
    rightmost = leaves[-1]

    # Left neighbor = second last, if it exists
    left_neighbor = leaves[-2] if len(leaves) > 1 else None

    return rightmost, left_neighbor
  
  
  # Flatten the UE list that contains strings like '2-4' to return a flat list of integers
  def parse_ues(self, ues):
    processed = []
    if ues:
      for ue in ues:
        if ue != '-1':
          if isinstance(ue, str) and "-" in ue:
            parts = ue.split("-")
            processed.extend(int(x) for x in parts)
          else:
            processed.append(int(ue))
        else:
          processed.append(int(ue))

    return processed


  def to_dictionary(self):
    result = {}
    key = f"{self.prb_range[0]}-{self.prb_range[1]}"
    processed = self.parse_ues(self.ues)

    # Only include if it has UE devices
    if self.ues:  
      result[key] = processed

    for subgroup in self.subgroups:
      result.update(subgroup.to_dictionary())

    return result


  def print_tree(self, level=0):
    indent = "-" * level
    
    if self.collision_resolution_thread is None:
      print(f"|{indent} Group {self.prb_range}, UEs={self.ues}, test_ue={self.test_ue}")
    else: 
      print(f"|{indent} Group {self.prb_range}, UEs={self.ues}, test_ue={self.test_ue}, CR={self.collision_resolution_thread.is_alive()}")

    for sg in self.subgroups:
      sg.print_tree(level + 1)


  def count_groups(self):
    if not self.subgroups:
      return 1
    
    return sum(sg.count_groups() for sg in self.subgroups)
  


  def print_json(self):
    print(json.dumps(self.to_dictionary(), indent=2))

