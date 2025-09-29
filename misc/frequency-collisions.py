import numpy as np
import math
import random
import matplotlib.pyplot as plt
from scipy.stats import norm
import scipy.stats as stats

minislots = 10400
padding = 200

def calculate_k_type1(n:int, k_prime:int, delta:int):
  return 4 * n + 2 * k_prime + delta 

def calculate_k_type2(n:int, k_prime:int, delta:int):
  return 6 * n + k_prime + delta 

def calculate_positions(k_prime:int, delta:int, callback):
    positions = []

    n = 0
    while True:
        k = callback(n, k_prime, delta)
        if k >= 12:
            break
        positions.append(k)
        
        n += 1

    return positions

type1_positions = []
for k_prime in range(2):
    for delta in range(2):
        type1_positions.append(calculate_positions(k_prime=k_prime, delta=delta, callback=calculate_k_type1))

type2_positions = []
for k_prime in range(2):
    for delta in range(3):
        type2_positions.append(calculate_positions(k_prime=k_prime, delta=delta, callback=calculate_k_type2))


def get_transmission_arrivals_per_prb(transmissions_per_slot):
    
    transmission_arrivals_per_prb = np.zeros(shape=(N_PRB, transmissions_per_slot.size))
    for time_index in range(transmissions_per_slot.size):
        for _ in range(transmissions_per_slot[time_index]):

            prb_indices = random.sample(range(N_PRB), n_prb)
            transmission_arrivals_per_prb[prb_indices, time_index] += 1

    return transmission_arrivals_per_prb


def get_dmrs_grid(transmission_arrivals_per_prb):
   
    dmrs_grid = np.zeros(shape=(N_PRB * 12, transmission_arrivals_per_slot.size))
    for prb_index in range(transmission_arrivals_per_prb.shape[0]):
        for time_index in range(transmission_arrivals_per_prb.shape[1]):
            for _ in range(int(transmission_arrivals_per_prb[prb_index, time_index])):
                for frequency_index in random.choice(dmrs_indices):
                    dmrs_grid[prb_index * 12 + frequency_index, time_index] += 1

    return dmrs_grid


def get_dmrs_data_grid(transmission_arrivals_per_prb):
    dmrs_data_grid = np.copy(dmrs_grid)
    for time_index, _ in enumerate(zip(*dmrs_grid)):
        for prb_index in range(N_PRB):
            for _ in range(int(transmission_arrivals_per_prb[prb_index, time_index])):                
                ld = random.choice([2,4,7])
                for data_index in range(ld - 1): # ld = dmrs + data
                    if time_index + data_index + 1 >= dmrs_data_grid.shape[1]:
                        break
                
                    dmrs_data_grid[prb_index * 12 : (prb_index + 1) * 12, time_index + data_index + 1] += 100

    return dmrs_data_grid


# def count_successfully_decoded_dmrs(ofdm_grid):
#     successfully_decoded_dmrs = 0
#     for column in zip(*ofdm_grid): 
#         for prb_index in range(M):
#             for i in dmrs_indices:
#                 if np.all(np.array(column)[prb_index * 12 + np.array(i)] == 1):
#                     successfully_decoded_dmrs += 1

#     return successfully_decoded_dmrs


def count_successfully_decoded_dmrs(ofdm_grid):

  subcarrier_count, symbol_count = ofdm_grid.shape
  prb_count = subcarrier_count // 12  # 12 subcarriers per PRB

  successfully_decoded_dmrs = 0
  for symbol_index in range(symbol_count):
    for prb_index in range(prb_count):
        prb_base = prb_index * 12
        for dmrs_pattern in dmrs_indices:
          indices = [prb_base + offset for offset in dmrs_pattern]
          if all(ofdm_grid[i, symbol_index] == 1 for i in indices):
            successfully_decoded_dmrs += 1

  return successfully_decoded_dmrs


############################
N = 10000 # Number of URLLC users
N_PRB = 20 # Number of available PRBs for URLLC
l=1.25e-5 # Poisson λ
############################


dmrs_indices = type1_positions + type2_positions
dmrs_indices = [list(i) for i in dict.fromkeys(map(tuple, dmrs_indices))]
print('DMRS positions:', dmrs_indices)

N_DMRS = len(dmrs_indices)
############################ DMRS-DMRS Collisions ############################

n_prb = 4

# 1. Calculation
p_ra = lambda l: 1 - math.exp(-l)
p_prb = p_ra(l) * (n_prb / N_PRB)
p_dmrs = p_prb / N_DMRS
p1 = N * p_dmrs  * (1 - p_dmrs)**(N - 1)
print('1. Probability (DMRS-DMRS):', round(p1, 4))


transmission_arrivals = np.random.poisson(lam=l, size=(N, minislots))
transmission_arrivals_per_slot = np.sum(transmission_arrivals, axis=0)
transmission_arrivals_per_prb = get_transmission_arrivals_per_prb(transmission_arrivals_per_slot)


# 2. Simulation
dmrs_grid = get_dmrs_grid(transmission_arrivals_per_prb)
successful_dmrs_decoding = count_successfully_decoded_dmrs(dmrs_grid) / (N_PRB * N_DMRS * dmrs_grid.shape[1])
print('2. Measurement (DMRS-DMRS):', round(successful_dmrs_decoding, 4))


############################ DMRS-DATA Collisions ############################

# 1. Calculation
E_S = np.sum(np.array([2,4,7]) - 1) / 3
p2 = math.exp(-N * p_prb * E_S)
ps = p1 * p2
print('1. Probability (DMRS-DATA):', round(ps, 4))



# 2. Simulation
dmrs_data_grid = get_dmrs_data_grid(transmission_arrivals_per_prb)
dmrs_data_grid = dmrs_data_grid[:,padding:-padding]


successful_dmrs_decoding = count_successfully_decoded_dmrs(dmrs_data_grid) / (N_PRB * N_DMRS * dmrs_data_grid.shape[1])
print('2. Measurement (DMRS-DATA):', round(successful_dmrs_decoding, 4))


successfully_decoded_dmrs_per_symbol = []
for i in range(dmrs_grid.shape[1]):
    successes = count_successfully_decoded_dmrs(dmrs_grid[:, i:i+1])
    successfully_decoded_dmrs_per_symbol.append(successes / (N_PRB * N_DMRS))


# STD
gamma = 1 + ((n_prb - 1) / (N_PRB - 1))
sigma = gamma * math.sqrt((ps * (1 - ps)) / (N_PRB * N_DMRS)) 

# Compute alpha and beta 
alpha = ((ps * (1 - ps)) / (sigma ** 2) - 1) * ps
beta = (alpha / ps) * (1 - ps) 

# Lower and Upper bound from Beta distribution
threshold = stats.beta.ppf(0.1, alpha, beta), stats.beta.ppf(0.9, alpha, beta)


print("Valid 5% threshold (Q):", threshold)



