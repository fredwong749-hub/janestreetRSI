#!/bin/bash
# usage: quote.sh label dataset schema symbols stype_in start end
K=$(cat ~/.config/databento/api_key)
lab=$1; shift
c=$(curl -s -u "$K:" -G https://hist.databento.com/v0/metadata.get_cost -d dataset=$1 -d schema=$2 -d symbols=$3 -d stype_in=$4 -d start=$5 -d end=$6 -d mode=historical-streaming)
s=$(curl -s -u "$K:" -G https://hist.databento.com/v0/metadata.get_billable_size -d dataset=$1 -d schema=$2 -d symbols=$3 -d stype_in=$4 -d start=$5 -d end=$6)
echo "$lab|$1|$2|$3|$4|$5|$6|USD $c|bytes $s"
