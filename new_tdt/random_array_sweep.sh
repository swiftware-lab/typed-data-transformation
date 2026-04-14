#!/bin/bash


mkdir random_sweep

 for r in 1 2 4 8 16 32; do
   for b in 16 32 64 128 256 512; do
     echo "=== running r=${r} b=${b} ===";
     /home/kazem/development/big-data-compression/new_tdt/cmake-build-release/tdt_bench -c ENUM -r "$r" -b "$b" -i RANDOM -o "random_sweep/random_${r}_${b}";
   done
   done