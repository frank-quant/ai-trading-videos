import pandas as pd
core = pd.read_csv(r"strategies/research/overlay_lab/results/engine_core.csv")
g = pd.read_csv(r"strategies/research/overlay_lab/results/engine_grid.csv")
for nm in ["base_single_k1_g0.5_po1","hyst_b10_single_k1_g0.5_po1","base_two_phase_24h_g0.9","hyst_b10_two_phase_24h_g0.9","a_scaleNew_f0.3_g0.5_po1","a_scaleNew_f0.3_g0.9_po1","c_resetRebuild_f0.3_g0.5_po1"]:
    r = core[core.name == nm].iloc[0]
    print(nm, "|", " ".join("%s:%.2f" % (t, r["sh_" + t]) for t in ["2021","2022","2023","2024H1","2024H2","2025H1"]), "| eqSh", " ".join("%.2f" % r["eqsh_" + t] for t in ["2021","2022","2023","2024H1","2024H2","2025H1"]))
for nm in ["a_scaleNew_f0.2_g0.9","c_resetRebuild_f0.2_g0.9","b_blockNew_g0.9","d_offSlots1_g0.9"]:
    r = g[g.name == nm].iloc[0]
    print(nm, "|", " ".join("%s:%.2f" % (t, r["sh_" + t]) for t in ["2021","2022","2023","2024H1","2024H2","2025H1"]))
