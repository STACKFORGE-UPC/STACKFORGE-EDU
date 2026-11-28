"""
Script de prueba para generar_plan_de_accion_dinamico y /agente/chat endpoint.
Ejecutar desde la raíz: python backend/_test_dinamico.py
"""
import sys
sys.path.insert(0, "backend")

# --- Test 1: generar_plan_de_accion_dinamico directo ---
print("=" * 60)
print("TEST 1: generar_plan_de_accion_dinamico (A003)")
print("=" * 60)
from asistente_rag import generar_plan_de_accion_dinamico

r = generar_plan_de_accion_dinamico(
    "A003",
    "El alumno muestra una preocupante falta de interes en IT y alto ausentismo. Que hago?",
    usar_ollama=False,
)
print(f"Motor: {r['motor']}")
print(f"Estrategias recuperadas: {len(r['estrategias_recuperadas'])}")
for i, est in enumerate(r['estrategias_recuperadas'], 1):
    print(f"  [{i}] fuente={est.get('fuente','?')} score={est.get('score',0):.3f}")
print("\nRESPUESTA:\n")
print(r["respuesta"][:1200])

# --- Test 2: Orquestador enrutando a generar_plan_de_accion_dinamico ---
print("\n" + "=" * 60)
print("TEST 2: ejecutar_consulta_orquestada con alumno A003")
print("=" * 60)
from agente_orquestador import ejecutar_consulta_orquestada

r2 = ejecutar_consulta_orquestada("diagnostico para alumno A003 con ausentismo critico")
print(f"Tool used: {r2['tool_used']}")
print(f"Status: {r2['status']}")
print(f"Motor (data): {r2.get('response_data', {}).get('motor', 'N/A')}")
print(f"Alumno (data): {r2.get('response_data', {}).get('alumno_id', 'N/A')}")
print("\nRESPUESTA ORQUESTADOR (primeros 800 chars):\n")
print(r2["response_text"][:800])

# --- Test 3: FastAPI endpoint /agente/chat ---
print("\n" + "=" * 60)
print("TEST 3: POST /agente/chat via TestClient")
print("=" * 60)
import servidor_api as s
from fastapi.testclient import TestClient
c = TestClient(s.app)
resp = c.post("/agente/chat", json={"pregunta": "diagnostico para alumno A003 con ausentismo critico"})
print(f"Status HTTP: {resp.status_code}")
body = resp.json()
print(f"Tool used: {body.get('tool_used')}")
print(f"Status agent: {body.get('status')}")
motor_in_data = body.get('response_data', {}).get('motor', 'N/A')
alumno_in_data = body.get('response_data', {}).get('alumno_id', 'N/A')
print(f"Motor (data): {motor_in_data}")
print(f"Alumno (data): {alumno_in_data}")
print("\nTESTS PASADOS ✅" if resp.status_code == 200 else "\nFALLO ❌")
