# Example Configurations

This directory contains example `product.yaml` configurations.

## Available Examples

| File | Description |
|------|-------------|
| `multi-repo-product.yaml` | Multi-repository product with frontend, backend, operator, and tests |

## Using an Example

Copy the example to the project root:

```bash
cp examples/multi-repo-product.yaml product.yaml
```

Or use the environment variable:

```bash
export PRODUCT_CONFIG_PATH=examples/multi-repo-product.yaml
uv run cli.py setup
```

## Contributing Examples

Want to add a configuration for your product? Submit a PR with:

1. A new `<product>-product.yaml` file
2. Clear comments explaining the configuration
3. Update this README with your example

See [CONTRIBUTING.md](../CONTRIBUTING.md) for contribution guidelines.
