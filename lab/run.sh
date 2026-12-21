set -e
mkdir -p lab/out
python lab/v2/sectors_dump.py 2>&1 | tee lab/out/sectors_dump.log
