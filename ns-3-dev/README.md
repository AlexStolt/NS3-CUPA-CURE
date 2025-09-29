# Important Information

This implementation is based on [commit](https://gitlab.com/ns-3-dev-nr-configuredgrant/nr) ```dde2423dd683033a80d711f7cd6475bfe49d99ec```.

## Install

1. ```sudo apt-get install libc6-dev sqlite sqlite3 libsqlite3-dev```
2. ```./ns3 configure --enable-examples --enable-tests```

## Run
1. ```python3 ric/xapp.py```
2. ```./ns3 run scratch/ConfiguredGrant_firstTest > /dev/null 2>&1```
