## What & why


## Checklist

- [ ] `pytest` is green locally (`pip install -e ".[dev,agents,ingest,api,observability,mcp]" && pytest`)
- [ ] Commits are signed off (`git commit -s`) — thinqee accepts contributions under the
      [DCO](https://developercertificate.org/); see [`CONTRIBUTING.md`](../CONTRIBUTING.md)
- [ ] If the widget sources or `faces.json` changed: `thinqee face build-widget` was re-run
