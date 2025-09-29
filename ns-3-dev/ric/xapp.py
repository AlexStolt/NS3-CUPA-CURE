import json
import socket
import threading
import numpy as np
import copy

from utils import *

# Hack to read HTB
import utils 


global number_of_edges_per_node


DEBUG = False

# Enables logic from https://arxiv.org/abs/2208.10423 if True
STOCHASTIC_EXTENSION_RRC = False
STOCHASTIC_EXTENSION_MAC = True

cure_rt_running = False 
dos_start_ts = -1
ts = -1

# By default split groups by 2 (CURE)
rrc_split_factor = 2


HOST = '127.0.0.1'  # Localhost
ofdm_grid_mac = None
ofdm_grid_rrc = None

ue_bler = {}

root = Group(prb_range=(0, 105))
lookback_symbols_mac = 1 * 12 # 12 in ns-3 corresponds to the 14 symbols in 3GPP
lookback_symbols_rrc = 10 * 12 # 12 in ns-3 corresponds to the 14 symbols in 3GPP

type1_positions = []
for k_prime in range(2):
  for delta in range(2):
    type1_positions.append(get_dmrs_indices(k_prime=k_prime, delta=delta, callback=calculate_k_type1))


type2_positions = []
for k_prime in range(2):
    for delta in range(3):
        type2_positions.append(get_dmrs_indices(k_prime=k_prime, delta=delta, callback=calculate_k_type2))


dmrs_indices = type1_positions # + type2_positions
dmrs_indices = [list(i) for i in dict.fromkeys(map(tuple, dmrs_indices))]



def count_successfully_decoded_dmrs(ofdm_grid):

  subcarrier_count, symbol_count = ofdm_grid.shape
  prb_count = subcarrier_count // 12  # 12 subcarriers per PRB

  successfully_decoded_dmrs = 0
  for symbol_index in range(symbol_count):
    for prb_index in range(prb_count):
        prb_base = prb_index * 12
        for dmrs_pattern in dmrs_indices:
          indices = [prb_base + offset for offset in dmrs_pattern]
          values = [ofdm_grid[i, symbol_index] for i in indices]

          if all(v == 1 for v in values) or all(v == 0 for v in values):
            successfully_decoded_dmrs += 1

  return successfully_decoded_dmrs



def fill_slot(data):
  slot = np.zeros((106 * 12, 12), dtype=int)

  # data = []
  if not data:
    return slot
  
  for item in data:
    if item['rnti'] < 0:
      return None
    
    if item['contains_dmrs']:
      for prb_index in range(item['rbg_start_index'], item['rbg_start_index'] + item['rbg_count']):
        for re_index in dmrs_indices[item["dmrs"]]:
          slot[prb_index * 12 + re_index, item["symbol_start_index"]] += 1

      # As DMRS was written, move the starting symbol index right by one to start writing data
      item["symbol_start_index"] += 1
      item["symbol_count"] -= 1
    
    # Write data 
    if item["symbol_count"] > 0:
      slot[
        item["rbg_start_index"] * 12 : (item["rbg_start_index"] + item["rbg_count"]) * 12,
        item["symbol_start_index"] : item["symbol_start_index"] + item["symbol_count"]
      ] += 100

  return slot


def calculate_bler(data, slot):
  global ue_bler

  for item in data:
    if item['rnti'] < 0:
      return
    
    ue_bler.setdefault(item['rnti'], {
      "tx_count": 0,
      "error_count": 0,
      "error_flag": False # This flag is used to 
    })

    # If it does not contain DMRS it was taken into consideration the previous slot
    if item['contains_dmrs']:
      ue_bler[item['rnti']]["tx_count"] += 1

    # Lets say that only this UE transmitted, how would the slot look like
    isolated_ue_slot = fill_slot([item])

    # We do not care where the UE does not transmit (0 where 0) otherwise remove its TX from the actual slot
    collisions_slot = np.where(isolated_ue_slot != 0, slot - isolated_ue_slot, 0)
    
    # If at least one value is not zero a collision occurred for this TB
    if np.any(collisions_slot != 0):
      if item['contains_dmrs']:
        ue_bler[item['rnti']]["error_count"] += 1

        # This flag is used to avoid counting collision again on the next slot (if it is inter-slot)
        ue_bler[item['rnti']]["error_flag"] = True
      
      else: # This is the slot beginning

        if not ue_bler[item['rnti']]["error_flag"]:
          # This collision did not start the previous slot
          ue_bler[item['rnti']]["error_count"] += 1
        
        else:
          # Do not measure collision (has already been measured on the previous slot)
          ue_bler[item['rnti']]["error_flag"] = False
    
    else:
      # Set back to the default value as no collision occurred this slot
      ue_bler[item['rnti']]["error_flag"] = False



################################# RRC #################################
def RRC_control_loop():
  global number_of_edges_per_node
  global rrc_split_factor
  global cure_rt_running
  global ofdm_grid_mac
  global ofdm_grid_rrc
  global dos_start_ts
  global ts

  PORT = 8000
  
  server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
  server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

  server_socket.bind((HOST, PORT))
  server_socket.listen()

  print(f'RRC Control Loop Listening on {HOST}:{PORT}')

  client_socket, client_address = server_socket.accept()

  group_initialized = False

  while True:
    json_data = client_socket.recv(1024 * 1024 * 1024)
    
    if not json_data:
      client_socket.close()
      exit(f'Client {client_address} Disconnected...')
    
    data = json.loads(json_data.decode().strip())

    # Set the timestamp (this is the time in the gNB)
    if data:        
      ts = data[-1]['ts'] 
    
    # Initialize the groups
    if not group_initialized:
      for ue in data:
        if(ue["helper_rnti"] != -1):
          a, b = sorted([ue["rnti"], ue["helper_rnti"]])
          root.add_ue(f"{a}-{b}")
        else:
          root.add_ue(f'{ue["rnti"]}')

      malicious_nodes_print = [n for n in root.graph.nodes if "-" in str(n)]
      print(f'Malicious Nodes ({len(malicious_nodes_print)}): {malicious_nodes_print}')
      
      number_of_edges_per_node = (len(malicious_nodes_print) / 2)

      benign_nodes_print = [n for n in root.graph.nodes if "-" not in str(n)]
      print(f'Benign Nodes ({len(benign_nodes_print)}): {benign_nodes_print}')

      group_initialized = True

   
    while True:
      # RRC will decide if it wants to split or merge the group based on the previous 10ms (10 slots)
      group_split = False
      group_merged = False

      for prb_range in root.to_dictionary().copy():
        start, end = prb_range.split("-")
        start, end = int(start), int(end)

        group, higher, lower = root.find_leaf_neighbors((start, end))
        if not group:
          continue
        
        if not group.ues:
          continue

        # Start after 200ms to avoid system startup
        if ts < 200:        
          continue
      
        # This group is empty after collision resolution and should be merged to a lower
        if '-1' in group.ues:
          
          # Handles cases like {'0-52': [...], '53-79': [-1], '80-105': [...]}: '0-52' <- '53-79'
          if lower and (lower.collision_resolution_thread is None or not lower.collision_resolution_thread.is_alive()):

            group_fully_merged, _ = lower.merge_neighbor_ue(group)
            group_merged = group_merged or group_fully_merged

            if DEBUG:
              print(f'Merging {lower.prb_range} <- {group.prb_range}')
            if group_merged:
              break

          continue
        
        # Handles cases like {'0-26': [-1], '27-105': [...]}: '0-26' -> '27-105' 
        if lower and '-1' in lower.ues and (lower.collision_resolution_thread is None or not lower.collision_resolution_thread.is_alive()):
            
            group_fully_merged, _ = group.merge_neighbor_ue(lower)
            group_merged = group_merged or group_fully_merged

            if DEBUG:
              print(f'Merging {lower.prb_range} -> {group.prb_range}')

            if group_merged:
              break

        # Malicious activity in the last 10ms
        if ofdm_grid_rrc is None or ofdm_grid_rrc.shape[1] < lookback_symbols_rrc:
          continue
        
        lower_collision_detection_threshold, _ = group.calculate_collision_detection_threshold(is_rrc=True)
        is_malicious = count_successfully_decoded_dmrs(ofdm_grid_rrc[start * 12 : (end + 1) * 12, -lookback_symbols_rrc:]) / ((end - start + 1) * N_DMRS * lookback_symbols_rrc) < lower_collision_detection_threshold
        is_malicious = is_malicious or (group.collision_resolution_thread is not None and group.collision_resolution_thread.is_alive())

        if VERSION == OPTIONS.V1_INTRA or VERSION == OPTIONS.V2_INTRA:
          is_malicious = False

        if STOCHASTIC_EXTENSION_RRC and VERSION != OPTIONS.V1_INTRA and VERSION != OPTIONS.V2_INTRA:
          if group.rrc_budget < 0:
            group.rrc_budget = 4

          if DEBUG:
            print(f'[RRC] Group {group.prb_range} Budget {group.rrc_budget} Counter {group.rrc_counter}')
          
          rrc_threshold = 3
          if group.rrc_counter < rrc_threshold and group.rrc_budget > 0:
            group.rrc_budget = group.rrc_budget - 1 

            if is_malicious:
              group.rrc_counter = group.rrc_counter + 1
            else:
              group.rrc_counter = group.rrc_counter - 1

          if group.rrc_budget != 0 and group.rrc_counter < rrc_threshold:
            continue
          
          # If there is rrc_budget the group is malicious
          if group.rrc_counter >= rrc_threshold:
            is_malicious = True
          else:
            is_malicious = False

          # Reset
          group.rrc_counter = 0
          group.rrc_budget = -1
          
        if is_malicious and dos_start_ts < 0:
          dos_start_ts = data[-1]['ts']

        if VERSION == OPTIONS.RT:
          rrc_split_factor = min(18, (end - start + 1) // n_prb)
        

        # Verify that the resulting PRB range per subgroup is sufficient for UE scheduling
        if is_malicious and group.test_ue is None and (end - start + 1) / rrc_split_factor >= n_prb and rrc_split_factor >= 2 and root.count_groups() < 18 and not cure_rt_running:
          
          print(f"\033[91m[RRC] Splitting {prb_range} by {rrc_split_factor}\033[00m")
          
          # Used to know when to exit at the MAC control loop
          cure_rt_running = True

          while group.collision_resolution_thread and group.collision_resolution_thread.is_alive():
            
            # Signal to stop thread
            group.stop_event.set()

            # Unblock the thread
            group.collision_status.put(-1)
          
          group.split(rrc_split_factor)
          
          # At least one new group was created 
          group_split = True

        # This group is not malicious and no collision resolution is running in this group
        elif (
          VERSION == OPTIONS.RT 
          or ( 
            not is_malicious 
            and group.test_ue is None 
            and (
              group.collision_resolution_thread is None 
              or not group.collision_resolution_thread.is_alive()
            )
          )):

          if lower and lower.test_ue is None and (lower.collision_resolution_thread is None or not lower.collision_resolution_thread.is_alive()):
            
            if VERSION == OPTIONS.RT:
              group, quarantine_neighbor = root.find_quarantine_group()

            higher_group_prb_range = group.prb_range
            lower_group_prb_range = lower.prb_range

            # Direction of merge is from current group to lower (group -> lower) 
            group_fully_merged, lower.test_ue = lower.merge_neighbor_ue(group)
            if VERSION != OPTIONS.RT:
              group_merged = group_merged or group_fully_merged
            else:
              group_merged = group_merged or (not group.ues)
              
              # This is a quick hack required to merge the quaritine group to its neighbor and not to another group
              # Example: In 1-10:[1] 10-20:[2] 20-30:[3] merging to create 1-10:[1,3] should extent 
              # the 10-20:[2] to 10-30:[20] not the [1,3] to 1-30:[1,3] which will overlap the 10-20:[2]  
              if group_merged:
                start = min(group.prb_range[0], quarantine_neighbor.prb_range[0])
                end   = max(group.prb_range[1], quarantine_neighbor.prb_range[1])
                quarantine_neighbor.prb_range = (start, end)

            if lower.test_ue:
              print(f"\033[94m[RRC] Merging UE {lower.test_ue} from current {higher_group_prb_range} to lower {lower_group_prb_range}\033[00m")
            else:
              print(f"\033[94m[RRC] Merging empty group from current {higher_group_prb_range} to lower {lower_group_prb_range}\033[00m")
            print(ts)
            if group_merged:
              break
      

      # If at least one group was created the stats of each group will change, thus reset 
      if group_split or group_merged:
        if DEBUG:
          print(f'[RRC] Resetting MAC OFDM [Split: {group_split}, Merged: {group_merged}] -> 0')
       
        # Remove empty groups to avoid being found later (this is necessary when RRC merges and destroys groups)
        root.prune_empty_groups()

        # Print scheduling tree
        root.print_tree()

        ofdm_grid_mac = None

      # All groups bubbled up 
      if not group_merged:
        break

    # Reset OFDM grid to get fresh measurements 
    if ofdm_grid_rrc is not None and ofdm_grid_rrc.shape[1] >= lookback_symbols_rrc:
      if DEBUG:
        print(f'[RRC] Resetting RRC OFDM {ofdm_grid_rrc.shape[1]} -> 0')
     
      ofdm_grid_rrc = None

    if DEBUG:
      print(f"\033[93mRIC to RRC {root.to_dictionary()}\033[0m")
    
    response = json.dumps(root.to_dictionary()) + "\n"
    client_socket.sendall(response.encode())



################################# MAC #################################
def MAC_control_loop():
  global cure_rt_running
  global ofdm_grid_mac
  global ofdm_grid_rrc
  global dos_start_ts
  global ts

  PORT = 4000
  server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
  server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

  server_socket.bind((HOST, PORT))
  server_socket.listen()

  print(f'MAC Control Loop Listening on {HOST}:{PORT}')

  client_socket, client_address = server_socket.accept()

  while True:
    json_data = client_socket.recv(1024 * 1024 * 1024)
    if not json_data:
      client_socket.close()
      exit(f'Client {client_address} Disconnected...')

    data = json.loads(json_data.decode().strip())    
    slot = fill_slot(copy.deepcopy(data))
    
    calculate_bler(data, slot)

    # Set the timestamp (this is the time in the gNB)
    if data:        
      ts = data[-1]['ts'] 

    # Exit and display measurements
    finished = True and len(root.to_dictionary()) != 0

    if VERSION == OPTIONS.RT:
      if not cure_rt_running:
        finished = False

    for prb_range in root.to_dictionary().copy():
      start, end = prb_range.split("-")
      start, end = int(start), int(end)

      # No collision resolution has started
      if dos_start_ts < 0:
        finished = False
        break

      # It should be a single group
      if start != 0 or end != 105:
        finished = False
        break
      
      group = root.find_group_by_prb_range((start, end))

      # This group is still running collision resolution
      if group.collision_resolution_thread is not None:
        finished = False
        break

      # The merged UE from RRC has not been verified yet
      if group.test_ue is not None:
        finished = False
        break
    
    # Exit as collisions were resolved
    if finished:
      root.print_tree()

      bler_cdf = []
      for rnti in root.graph.nodes:
        try:
          if int(rnti) in ue_bler:
            bler_cdf.append(float(ue_bler[int(rnti)]['error_count']) / float(ue_bler[int(rnti)]['tx_count']))
        except:
          continue # rnti is malicious for example 2-4 or 1-3 (rnti + helper)
      bler_cdf = np.array(sorted(bler_cdf))


      TP = 0 # True-Positive: The UE is malicious AND we said it is malicious
      FP = 0 # False-Positive: The UE is benign BUT we said it is malicious
      for rnti in malicious_ues:
        if '-' not in rnti:
          FP += 1
        else:
          TP += 1
      
      TN = 0 # True-Negative: The UE is benign AND we said it is benign
      FN = 0 # False-Negative: The UE is malicious BUT we said it is benign
      for rnti in root.graph.nodes:
        if '-' not in rnti:
          TN += 1
        else:
          FN += 1

      # False Positive Rate (FPR): Among all benign UE devices, how many were incorrectly flagged as malicious
      try:
        FPR = FP / (FP + TN)
      except:
        FPR = -1
        
      # False Negative Rate (FNR): Among all malicious UE devices, how many we failed to detect
      try:
        FNR = FN / (FN + TP)
      except:
        FNR = -1

      print('Malicious UE devices:', malicious_ues)
      print('Benign UE devices:', root.graph.nodes)

      print(f'BLER: {bler_cdf}')

      print('ΔT(ms),FPR,FNR,HTD')
      hidden_terminals_detected = utils.HTD * number_of_edges_per_node
      real_number_of_edges = 2 * number_of_edges_per_node * number_of_edges_per_node
      print(f"{ts - dos_start_ts},{FPR},{FNR},{hidden_terminals_detected / real_number_of_edges}")
      exit()


    if ofdm_grid_mac is None:
      ofdm_grid_mac = slot
    else:
      if slot is not None:
        ofdm_grid_mac = np.hstack((ofdm_grid_mac, slot))
    
    if ofdm_grid_rrc is None:
      ofdm_grid_rrc = slot
    else:
      if slot is not None:
        ofdm_grid_rrc = np.hstack((ofdm_grid_rrc, slot))
    

    json_response = {}
    for prb_range in root.to_dictionary().copy():
      start, end = prb_range.split("-")
      start, end = int(start), int(end)

      group = root.find_group_by_prb_range((start, end))
      
      # Initially all UE devices can be scheduled
      if not group.sampled_nodes:
        json_response[prb_range] = group.parse_ues(group.graph.nodes)
      else:
        json_response[prb_range] = group.parse_ues(group.sampled_nodes)

      # Start after 200ms to avoid system startup
      if ts < 200:        
        continue

      # No need to check for malicious activity as this group consists of only one UE
      if len(group.ues) < 2:
        continue

      # Wait until we have enough symbols to measure and make a decision
      if ofdm_grid_mac is None or ofdm_grid_mac.shape[1] < lookback_symbols_mac:
        continue
      
      lower_collision_detection_threshold, _ = group.calculate_collision_detection_threshold(is_rrc=False)
      is_malicious = count_successfully_decoded_dmrs(ofdm_grid_mac[start * 12 : (end + 1) * 12, -lookback_symbols_mac:]) / ((end - start + 1) * N_DMRS * lookback_symbols_mac) < lower_collision_detection_threshold
      

      if STOCHASTIC_EXTENSION_MAC:
        if group.mac_budget < 0:
          group.mac_budget = 3

        if DEBUG:
          print(f'[MAC] Group {group.prb_range} Budget {group.mac_budget} Counter {group.mac_counter}')
        
        mac_threshold = 1
        if group.mac_counter < mac_threshold and group.mac_budget > 0:
          group.mac_budget = group.mac_budget - 1 

          if is_malicious:
            group.mac_counter = group.mac_counter + 1
          else:
            group.mac_counter = group.mac_counter - 1

        if group.mac_budget != 0 and group.mac_counter < mac_threshold:
          continue
        
        # If there is mac_budget the group is malicious
        if group.mac_counter >= mac_threshold:
          is_malicious = True
        else:
          is_malicious = False

        # Reset counter and budget
        group.mac_counter = 0
        group.mac_budget = -1
     
      if DEBUG:
        if is_malicious:
          print(f'\033[91m✗\033[0m [MAC] Group {group.prb_range} is malicious...')
        
        else:
          print(f'\033[92m✓\033[0m [MAC] Group {group.prb_range} is not malicious...')
       
      # Mark the beginning timestamp of a DoS attack
      if is_malicious and dos_start_ts < 0:
        dos_start_ts = data[-1]['ts']
 
      if is_malicious and not group.collision_resolution_thread:
        if group.test_ue is None and VERSION != OPTIONS.RT:
          # Start Collision Resolution 
          group.collision_resolution_thread = threading.Thread(target=group.collision_resolution, args=(VERSION, ))
          group.collision_resolution_thread.start()

          # This is used for race-conditions (do not unblock thread on the first iteration as the sampling might change)
          group.collision_resolution_thread_fresh = True
       
        elif group.test_ue is not None:
          # The recently moved UE cooperates with a UE from this group and thus is malicious
          print(f'\033[92m✓ [Inter-group Collision Resolution] Removing UE {group.test_ue} as it is malicious...\033[00m')
          
          # Remove test UE from response (ex 1: test_ue '1-3' will remove 1 and 3, ex 2: test_ue '1' will remove 1)
          test_ues = group.test_ue.split('-')
          for test_ue in test_ues:
            json_response[prb_range] = [ue for ue in json_response[prb_range] if ue != int(test_ue)]

          group.remove_ue(group.test_ue)


          # TODO: Fix the bug that occurs sometimes and blocks the thread when random.shuffle(self.ues) is enabled on ns-3-dev/ric/utils.py
          if len(group.ues) < 2 and VERSION == OPTIONS.RT:
            group.remove_ue(group.ues[-1])
            utils.HTD = utils.HTD + 2
            group.test_ue = None



      if group.collision_resolution_thread and group.collision_resolution_thread.is_alive():
        
        # Tell collision resolution if there is an edge on the active UE devices
        if not group.collision_resolution_thread_fresh:
          group.collision_status.put(int(is_malicious))
         
          if DEBUG:
            if is_malicious:
              print(f'\033[91m✗\033[0m Group {group.prb_range} is malicious...')
            else: 
              print(f'\033[92m✓\033[0m Group {group.prb_range} is not malicious...')

        # Allow unblocking as the first iteration has passed
        group.collision_resolution_thread_fresh = False

        # Get which UE devices should remain active
        json_response[prb_range] = group.parse_ues(group.random_nodes.get())
        
        if DEBUG:
          print(f'Setting {prb_range} with {json_response[prb_range]} for the next {lookback_symbols_mac} symbols...')
        
      # If test_ue existed it has been tested
      group.test_ue = None

    # Reset OFDM grid to get fresh measurements 
    if ofdm_grid_mac is not None and ofdm_grid_mac.shape[1] >= lookback_symbols_mac:
      if DEBUG:
        print(f'Resetting MAC OFDM {ofdm_grid_mac.shape[1]} -> 0')
     
      ofdm_grid_mac = None
    

    # Tell the gNB to do nothing
    if DEBUG:
      print('RIC to MAC', json_response, flush=True)

    json_response = json.dumps(json_response) + "\n"
    client_socket.sendall(json_response.encode())

t1 = threading.Thread(target=RRC_control_loop)
t2 = threading.Thread(target=MAC_control_loop)



t1.start()
t2.start()





t1.join()
t2.join()
