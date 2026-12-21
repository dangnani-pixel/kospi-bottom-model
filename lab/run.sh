set -e
mkdir -p lab/out
python lab/v2/fetch.py 2>&1 | tee lab/out/v2_fetch.log
