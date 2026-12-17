"""Run the `motor` CLI with near-universal codes kept in the tokenizer vocabulary (study only).

MOTOR's HierarchicalTokenizer keeps a code only if it is present in between min_fraction and 1 - min_fraction of the
training subjects (0.1%-99.9% by default). On INSPIRE, HOSPITAL_ADMISSION, HOSPITAL_DISCHARGE, OR_IN, OPERATION_ID,
WEIGHT and HEIGHT are in 99.985% of subjects. They are therefore left out, their events get no token and are dropped,
unless a non-core column (hadm_id, operation_id) gives them one. This wrapper appends every code above
1 - min_fraction to the vocabulary after the usual fit (weight 0, after every fitted entry, within vocab_size), then
runs the CLI unchanged. Only the tokenizer fit (preprocess_data) is affected; later steps load the saved dictionary.

    python force_common_codes.py preprocess_data --profile finetune config_file=... ...
"""

import sys

import motor._ora.models.tokenizer.hierarchical_tokenizer as hierarchical_tokenizer

_original = hierarchical_tokenizer.convert_statistics_to_msgpack


def convert_keeping_common_codes(statistics, vocab_size, num_numeric, ontology, min_fraction):
    result = _original(statistics, vocab_size, num_numeric, ontology, min_fraction)
    have = {entry["code_string"] for entry in result["vocab"] if entry["type"] == "code"}
    added = sorted(
        code for code, share in statistics["code_counts"].items() if share > 1 - min_fraction and code not in have
    )
    if len(result["vocab"]) + len(added) > vocab_size:
        raise SystemExit(f"vocab_size {vocab_size} leaves no room for {len(added)} near-universal codes")
    result["vocab"].extend({"type": "code", "code_string": code, "weight": 0.0} for code in added)
    print(f"force_common_codes: added {len(added)} near-universal codes to the vocabulary", flush=True)
    return result


hierarchical_tokenizer.convert_statistics_to_msgpack = convert_keeping_common_codes

if __name__ == "__main__":
    from motor.__main__ import main

    sys.argv = ["motor", *sys.argv[1:]]
    main()
