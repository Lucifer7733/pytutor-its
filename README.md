# PyTutor: an ontology-based intelligent tutoring system for Python conditional statements

COM7032M Artificial Intelligence, York St John University. A web tutor for beginner programmers that
diagnoses four misconceptions about Python `if` statements using an OWL ontology and the HermiT reasoner.
The ontology itself (`pytutor.owl`) is submitted separately with the report; this repository generates
an identical copy.

## Requirements
- Python 3.12 or later
- Java 11 or later (HermiT runs on Java; tested with OpenJDK 21)

## Run
    pip install -r requirements.txt
    python ontology/build_ontology.py        # 1. writes ontology/pytutor.owl (open it in Protégé 5.6)
    python baseline/export_baseline.py       # 2. writes baseline/content.json (rule-based baseline)
    python -m pytest -q                      # 3. 74 tests
    python app/app.py                        # 4. web tutor at http://127.0.0.1:5000
Steps 1 and 2 must run first: the tutor, the tests and the evaluation all read the files they write.
Set `PYTUTOR_KB=baseline` before step 4 to run the tutor on the baseline instead of the ontology.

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
