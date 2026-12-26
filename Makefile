demo:
	python3 -c "import sys,json; sys.path.insert(0,'src'); from profile import synthetic_demo; json.dump(synthetic_demo(), open('web/demo.json','w'), indent=2)"
	@echo "Serving synthetic demo at http://localhost:8000 (Ctrl+C to stop)"
	cd web && python3 -m http.server 8000
