#!/bin/bash
# Capture all scenes in three parallel lanes.
T=$(cd "$(dirname "$0")" && pwd); S=${FILM_WORK:-$PWD}; B=https://kindchain-independent.zengtaiyuan123.workers.dev; F=$S/out/film/clips
mkdir -p $F; cd $S
cap(){ NODE_PATH=/opt/node-tools/node_modules timeout 3600 node $T/film-clip.cjs $B $1 $F/$1 $2 30 9000 2>&1 | grep -E "frames|Error"; }
( TRACK=1 cap ink 26.5; cap venice 15; cap polar 15; cap forest 15 ) &
( cap kyoto 15; cap udaipur 15; cap europe 15 ) &
( cap serengeti 15; cap desert 15; cap louise 15; cap ocean 24.5 ) &
wait; echo ALL-DONE
