### Autozonepro

All Customizations

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch develop
bench install-app autozonepro
```

### Scanning units in Pack Items

On an existing installation, run `bench --site <site> migrate` to add the
**QR Codes** field to Packaging Details if it is missing.

1. Set the phone scanner app or handheld scanner to keyboard mode with an
   Enter or Tab suffix. Open a draft Packing List and choose **Pack Items**.
2. Select a product, enter its packed quantity and focus the adjacent QR field.
   The packer chooses the product because the unit number alone cannot identify it.
3. Scan one single-line QR code per unit. The cursor stays in the field. For seven
   units the counter must reach **7 of 7 scanned** before you can save the box.
4. Expand **Scanned units** to remove a mistaken scan and scan a replacement.
   Codes must be unique across the Packing List. Letters, spaces, dashes and
   punctuation are accepted. Avoid commas when registering codes for rewards.
5. Enter the box type and weight, then choose **Save Box**.

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/autozonepro
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### CI

This app can use GitHub Actions for CI. The following workflows are configured:

- CI: Installs this app and runs unit tests on every push to `develop` branch.
- Linters: Runs [Frappe Semgrep Rules](https://github.com/frappe/semgrep-rules) and [pip-audit](https://pypi.org/project/pip-audit/) on every pull request.


### License

mit
