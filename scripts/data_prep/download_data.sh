#!/usr/bin/env bash
# Re-fetch all raw inputs (public, licensed for reuse; see data/metadata/DATASET_LICENSES.md).
set -euo pipefail
cd "$(dirname "$0")/../../data/raw"
mkdir -p mtconnect uci cmapss valentine
curl -sL -o mtconnect/MTConnectDevices_2.7.xsd https://raw.githubusercontent.com/mtconnect/schema/master/MTConnectDevices_2.7.xsd
curl -sL -o mtconnect/MTConnectSysMLModel.xml https://raw.githubusercontent.com/mtconnect/mtconnect_sysml_model/master/MTConnectSysMLModel.xml
for id in 294 551 601 851; do curl -sL -o uci/uci_$id.csv "https://archive.ics.uci.edu/static/public/$id/data.csv"; done
mkdir -p uci_meta; for id in 294 316 447 551 601 791 851; do curl -s -o uci_meta/uci_$id.json "https://archive.ics.uci.edu/api/dataset?id=$id"; done
curl -sL -o uci/naval.zip "https://archive.ics.uci.edu/static/public/316/condition+based+maintenance+of+naval+propulsion+plants.zip"
curl -sL -o uci/hydraulic.zip "https://archive.ics.uci.edu/static/public/447/condition+monitoring+of+hydraulic+systems.zip"
curl -sL -o uci/metropt3.zip "https://archive.ics.uci.edu/static/public/791/metropt+3+dataset.zip"
curl -sL -o cmapss/CMAPSSData.zip https://data.nasa.gov/docs/legacy/CMAPSSData.zip
curl -sL -C - -o valentine/Valentine-datasets.zip "https://zenodo.org/api/records/5084605/files/Valentine-datasets.zip/content"
mkdir -p uci/naval uci/hydraulic uci/metropt3
unzip -q -o -j uci/naval.zip "UCI CBM Dataset/data.txt" "UCI CBM Dataset/Features.txt" "UCI CBM Dataset/README.txt" -d uci/naval
unzip -q -o uci/hydraulic.zip description.txt documentation.txt profile.txt TS1.txt FS1.txt CE.txt CP.txt SE.txt VS1.txt -d uci/hydraulic
for f in PS1 PS2 EPS1 FS2 TS2; do unzip -p uci/hydraulic.zip $f.txt | head -20 > uci/hydraulic/${f}_head20.txt; done
unzip -p uci/metropt3.zip "MetroPT3(AirCompressor).csv" | head -301 > uci/metropt3/metropt3_head300.csv
(cd cmapss && unzip -q -o CMAPSSData.zip train_FD001.txt readme.txt)
(cd valentine && unzip -q -o Valentine-datasets.zip "Valentine-datasets/Magellan/*" "Valentine-datasets/ChEMBL/Unionable/assays_horizontal_0_ac3_av/*" "Valentine-datasets/OpenData/Unionable/miller2_horizontal_0_ac3_av/*" "Valentine-datasets/TPC-DI/Unionable/prospect_horizontal_0_ac3_av/*" "Valentine-datasets/Wikidata/Musicians/Musicians_unionable/*")
echo "raw data ready"
