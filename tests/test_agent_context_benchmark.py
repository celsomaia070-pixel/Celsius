import pytest

from scripts.benchmark_agent_context import main, run_benchmark


def test_context_benchmark_requires_explicit_model_flag(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["benchmark_agent_context.py"])
    main()
    assert "Use --model" in capsys.readouterr().out


@pytest.mark.parametrize("samples", [0, 11])
def test_context_benchmark_rejects_invalid_samples_before_model_load(samples):
    with pytest.raises(ValueError, match="samples"):
        run_benchmark(None, samples=samples)
