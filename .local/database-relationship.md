
condition
- name
- description
- start_date
- end_date (Optional)

symptom
- name
- description
- date_time
- severity
- documents -> Document database
- condition -> Condition database

appointment
- name
- description
- date_time
- documents -> Document database
- condition -> Condition database (Optional)

medical_test
- name
- description
- date_time
- documents -> Document database
- condition -> Condition database (Optional)

note
- name
- description
- date_time
- documents -> Document database
- condition -> Condition database (Optional)
- activities -> Activity database (Optional)
- medications -> Medication database (Optional)
- food supplements -> Food Supplements database (Optional)
- analyses -> Analysis database (Optional)

measurement
- name
- description
- value
- unit
- start_date
- 

medication
- name
- description
- start_date
- end_date (Optional)
- posology
- condition -> Condition database (Optional)

document
- name
- description
- mime_type

food supplements
- name
- description
- start_date
- end_date (Optional)
- documents -> Document database

activity (sport, yoga)
- name
- description
- start_date
- end_date (Optional)
- documents -> Document database

analysis
- name
- description
- date_time
- condition -> Condition database
- symptoms -> Symptom database
- measurements -> Measurement database
- medications -> Medication database
- food supplements -> Food Supplements database
- documents -> Document database
- notes -> Note database
- activities -> Activity database
