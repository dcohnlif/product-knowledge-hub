# Contributing to Product Knowledge Hub

Thank you for your interest in contributing! This document provides guidelines and instructions for contributing.

## Code of Conduct

Please read and follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## How to Contribute

### Reporting Issues

- Check existing issues before creating a new one
- Use the issue templates when available
- Include clear steps to reproduce bugs
- Include your environment details (OS, Python version, etc.)

### Suggesting Features

- Open an issue describing the feature
- Explain the use case and benefits
- Be open to discussion about implementation approaches

### Pull Requests

1. **Fork the repository** and create your branch from `main`
2. **Set up the development environment:**
   ```bash
   git clone https://github.com/dcohnlif/product-knowledge-hub.git
   cd product-knowledge-hub
   uv sync
   ```

3. **Make your changes:**
   - Write clear, readable code
   - Follow the existing code style
   - Add tests for new functionality
   - Update documentation as needed

4. **Test your changes:**
   ```bash
   uv run pytest
   uv run cli.py validate product.yaml
   ```

5. **Commit your changes:**
   - Use clear, descriptive commit messages
   - Reference related issues in commits

6. **Push and create a Pull Request:**
   - Describe what your PR does
   - Link related issues
   - Be responsive to review feedback

## Development Setup

### Prerequisites

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) package manager
- Git 2.25+

### Installation

```bash
# Clone the repository
git clone https://github.com/dcohnlif/product-knowledge-hub.git
cd product-knowledge-hub

# Install dependencies
uv sync

# Verify installation
uv run cli.py --help
```

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=src

# Run specific test file
uv run pytest tests/test_bom.py
```

### Code Style

- We use standard Python conventions (PEP 8)
- Use type hints for function signatures
- Write docstrings for public functions and classes
- Keep functions focused and reasonably sized

### Project Structure

```
product-knowledge-hub/
├── src/                    # Main source code
│   ├── config.py          # Configuration loader
│   ├── bom.py             # Bill of Materials manager
│   ├── git_lens.py        # Git operations
│   └── mcp_server.py      # MCP server implementation
├── scripts/               # Setup and maintenance scripts
├── examples/              # Example configurations
├── docs/                  # Documentation
└── tests/                 # Test files
```

## Areas for Contribution

### Good First Issues

Look for issues labeled `good first issue` - these are great starting points for new contributors.

### Feature Ideas

- Additional MCP tools for specific use cases
- Support for more version control systems
- Performance optimizations
- Better error messages and diagnostics
- Documentation improvements
- Example configurations for popular projects

### Documentation

Documentation improvements are always welcome:
- Fix typos and clarify existing docs
- Add examples and tutorials
- Improve API documentation
- Translate documentation

## Questions?

If you have questions about contributing, feel free to:
- Open a discussion on GitHub
- Ask in the issue you're working on
- Reach out to maintainers

Thank you for contributing!
