# courier

Sends Courier's transactional email.

## Layout

- `courier/provider.py`: the provider client and its error types.
- `courier/models.py`: data passed into flows.
- `courier/flows/`: one module per email. A flow decides what to send and to whom.
- `tests/`: pytest suite. `tests/fakes.py` has a fake client that records sends and raises queued errors.

## Conventions

- Flows take the client and a `sleep` callable as arguments, so tests never sleep or touch the network.
- Python 3.10+, standard library only.

## Checks

- `python3 -m pytest -q`
