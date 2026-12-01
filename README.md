curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"text": "أبي أطلب 5 لابتوبات بقيمة 25 ألف على CC-IT", "employee_id": "E1007"}'
# {"answer": "تم الرفع (PR-1001): مبلغ 25,000 ريال يعتمده المدير المالي [H01.1]؛ أرفق عرضي سعر (ذكرت 0) [H01.2].", ...}
