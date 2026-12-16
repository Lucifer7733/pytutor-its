# PyTutor: an ontology-based intelligent tutoring system for Python conditional statements

COM7032M Artificial Intelligence, York St John University. A web tutor for beginner programmers that
diagnoses four misconceptions about Python `if` statements using an OWL ontology and the HermiT reasoner.
The ontology itself (`pytutor.owl`) is submitted separately with the report; this repository generates
an identical copy.

## Get the code
Repository: https://github.com/Lucifer7733/pytutor-its

**Option 1, with Git:**

    git clone https://github.com/Lucifer7733/pytutor-its.git
    cd pytutor-its

**Option 2, without Git:** open the repository page, click the green **Code** button, then
**Download ZIP**. Unzip it and open the `pytutor-its-main` folder (in VS Code: File → Open Folder).

Then follow Requirements and Run below, from inside that folder.

## Requirements
- Python 3.12 or later
- Java 11 or later (HermiT runs on Java; tested with OpenJDK 21). Check with `java -version`.
- Tested on Linux and on Windows (PowerShell in VS Code).

## Run
Optional: create a virtual environment first, `python -m venv .venv`, then activate it with
`.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux). On Windows, if
activation is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

    pip install -r requirements.txt
    python ontology/build_ontology.py        # 1. writes ontology/pytutor.owl (open it in Protégé 5.6)
    python baseline/export_baseline.py       # 2. writes baseline/content.json (rule-based baseline)
    python -m pytest -q                      # 3. 74 tests
    python app/app.py                        # 4. web tutor at http://127.0.0.1:5000

Steps 1 and 2 must run first: the tutor, the tests and the evaluation all read the files they write.
Set `PYTUTOR_KB=baseline` before step 4 to run the tutor on the baseline instead of the ontology.

## Reproduce the evaluation (report Section 4.6)
    python eval/run_all.py                   # E0–E9 -> results/*.json, figures/*.png (seed 20261125)
    python eval/verify_s1.py                 # E6: adds misconception M5 with no Python change
    python eval/export_inferred.py           # ontology/pytutor_inferred.owl with HermiT's inferences saved

Simulated learners are used throughout; no human data is involved.

## Deploy (report Section 4.4 and Appendix J)
    python ontology/build_ontology.py && python baseline/export_baseline.py
    docker build -f Dockerfile.ubuntu -t pytutor .
    docker run -d -p 8000:8000 pytutor
    python eval/http_smoke.py http://127.0.0.1:8000    # 15 end-to-end HTTP checks
    python eval/load_check.py http://127.0.0.1:8000    # 400 requests from 8 concurrent clients

## Layout
| Folder | Contents |
|---|---|
| `ontology/` | `build_ontology.py`: builds the OWL ontology (classes, properties, axioms, 45 individuals) |
| `pytutor/` | Knowledge layer (the only module that reads OWL), diagnosis, BKT learner model, recommender, explanations, competency questions |
| `baseline/` | Rule-based baseline over a JSON export of the same content (used to test whether the ontology is necessary) |
| `sim/` | Executable misconception models and simulated learners |
| `app/` | Flask web interface (CSRF protection, security headers) and `wsgi.py` for gunicorn |
| `tests/` | pytest suite (ontology, diagnosis, learner model and recommender, interface and security) |
| `eval/` | Evaluation and deployment-check scripts; `sus_score.py` scores the usability questionnaire |
