# Group 44

To reproduce the results reported in the paper:

1. From the repository root, navigate to the replication directory:
   ```bash
   cd post-m/replication_for_paper/
   ```

2. Extract both ZIP archives in `data/`, keeping the extracted files in that directory.

3. Activate a Python environment and install NumPy. I used Python 3.13.17.
   ```bash
   pip install numpy
   ```

4. From `post-m/replication_for_paper/`, run:
   ```bash
   python run_all.py
   ```

Results are printed to the terminal and saved as text files in `outputs/`.