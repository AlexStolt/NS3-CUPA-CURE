------------------------------------------------ 32 Bytes ------------------------------------------------





ric/xapp.py:
    l       = 0.001     # contrib/nr/model/nr-mac-scheduler-ofdma.cc (std::bernoulli_distribution bernoulli_distribution())
    N_DMRS  = 4         # contrib/nr/model/nr-mac-scheduler-ofdma.cc (std::vector<std::vector<int>> dmrs_indices)



##############################################################################################################################################################


# scratch/ConfiguredGrant_firstTest.cc:
uint32_t packetSize = 32;





# Setting ld in contrib/nr/model/nr-mac-scheduler-ofdma.cc:AssignULRBG()
ld = 2: +0.226000000s  [ CellId 2, bwpId 0] NrMacSchedulerOfdma:CreateUlDci(): UE 5 assigned RBG from 78 to 95 for 17 RBG and from 3 to 5 for 2 SYM.
ld = 4: +0.220000000s  [ CellId 2, bwpId 0] NrMacSchedulerOfdma:CreateUlDci(): UE 5 assigned RBG from 93 to 101 for 8 RBG and from 2 to 6 for 4 SYM.
ld = 7: +0.339000000s  [ CellId 2, bwpId 0] NrMacSchedulerOfdma:CreateUlDci(): UE 5 assigned RBG from 33 to 37 for 4 RBG and from 7 to 13 for 6 SYM.


ric/xapp.py:
    n_prb   = 4    
    E_S     = 7



##############################################################################################################################################################




# scratch/ConfiguredGrant_firstTest.cc:
uint32_t packetSize = 300;

# Setting ld in contrib/nr/model/nr-mac-scheduler-ofdma.cc:AssignULRBG()
ld = 2: +0.376000000s  [ CellId 2, bwpId 0] NrMacSchedulerOfdma:CreateUlDci(): UE 5 assigned RBG from 8 to 92 for 84 RBG and from 6 to 8 for 2 SYM.
ld = 4: +0.394000000s  [ CellId 2, bwpId 0] NrMacSchedulerOfdma:CreateUlDci(): UE 5 assigned RBG from 41 to 83 for 42 RBG and from 7 to 11 for 4 SYM.
ld = 7: +0.159000000s  [ CellId 2, bwpId 0] NrMacSchedulerOfdma:CreateUlDci(): UE 5 assigned RBG from 28 to 52 for 24 RBG and from 4 to 11 for 7 SYM.


ric/xapp.py:
    n_prb   = 24    
    E_S     = 7



##############################################################################################################################################################

ric/xapp.py:
    N_UE    = 10       # Number of URLLC users (non-malicious  + malicious / 2 (without the helpers)


# contrib/nr/model/nr-mac-scheduler-ns3.cc (const int MALICIOUS_UES = 4)
# scratch/ConfiguredGrant_firstTest.cc (uint16_t ueNumPergNb = 40)
# ric/xapp.py (N_UE = 38) Number of URLLC users (non-malicious  + malicious / 2 (without the helpers)


# 10 - 20%
# MALICIOUS_UES = 4
# ueNumPergNb = 12


# 10 - 40%
# MALICIOUS_UES = 8
# ueNumPergNb = 14



# 10 - 80%
# MALICIOUS_UES = 16
# ueNumPergNb = 18









# 100 - 20%
# MALICIOUS_UES = 40
# ueNumPergNb = 120



# 100 - 80%
# MALICIOUS_UES = 160
# ueNumPergNb = 180



ΔT = 17374 ms
BLER: [0.38888889 0.40909091 0.43333333 0.4375     0.46153846 0.47826087
 0.47826087 0.48148148 0.48717949 0.5        0.5        0.5
 0.5        0.51351351 0.52777778 0.52941176 0.53333333 0.53333333
 0.53846154 0.54166667 0.54545455 0.5625     0.5625     0.56410256
 0.57142857 0.57142857 0.57575758 0.57692308 0.58064516 0.58823529
 0.58823529 0.59090909 0.59322034 0.5952381  0.6        0.6
 0.61111111 0.61538462 0.61538462 0.62162162 0.62162162 0.625
 0.62857143 0.63157895 0.63157895 0.63265306 0.63414634 0.63414634
 0.63793103 0.63888889 0.64102564 0.64583333 0.64705882 0.65
 0.65217391 0.65306122 0.65789474 0.66037736 0.66037736 0.66666667
 0.67272727 0.67346939 0.68292683 0.70454545 0.71428571 0.71428571
 0.71428571 0.71641791 0.72       0.72727273 0.74545455 0.75757576
 0.76666667 0.77777778 0.78378378 0.78571429 0.79310345 0.80769231
 0.83333333 0.83783784]
FPR: 0.0
FNR: 0.1
HTD: 0.9
18 2
