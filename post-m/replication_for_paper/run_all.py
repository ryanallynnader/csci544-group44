import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDER = ["00_add_gold_labels.py", "figure_data_counts.py", "table_raters.py", "table_model_agreement.py",
         "table_model_stance_parent.py", "table_model_depth.py", "figure_answers_final.py", "table_human_agreement.py",
         "table_human_ai_comparison.py", "table_human_ai_set1.py", "table_gold_accuracy.py",
         "table_majority_transitions.py", "table_stance_new_voice.py", "table_real_vs_unrelated.py",
         "table_leave_one_model_out.py"]
(HERE / "outputs").mkdir(exist_ok=True)
for script in ORDER:
    print(f"\n{'=' * 100}\n{script}\n{'=' * 100}", flush=True)
    out = subprocess.run([sys.executable, "-B", str(HERE / script)], capture_output=True, text=True, check=True,
                         cwd=HERE, encoding="utf-8").stdout
    print(out, flush=True)
    (HERE / "outputs" / script.replace(".py", ".txt")).write_text(out, encoding="utf-8")
