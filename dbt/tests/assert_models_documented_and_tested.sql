-- Criterion 14: every model in this project has a description and at least one test,
-- in a .yml file in the same folder as the model.
{% set problems = [] %}
{% if execute %}
  {% for node in graph.nodes.values() if node.resource_type == 'model' and node.package_name == project_name %}
    {% set model_dir = node.original_file_path.rsplit('/', 1)[0] %}
    {% set yml_path = (node.patch_path or '').split('://')[-1] %}
    {% if not node.description %}
      {% do problems.append((node.name, 'no description')) %}
    {% endif %}
    {% if not yml_path or yml_path.rsplit('/', 1)[0] != model_dir %}
      {% do problems.append((node.name, 'no .yml file next to the model')) %}
    {% endif %}
    {% set ns = namespace(tests=0) %}
    {% for t in graph.nodes.values() if t.resource_type == 'test' and node.unique_id in t.depends_on.nodes and t.original_file_path == yml_path %}
      {% set ns.tests = ns.tests + 1 %}
    {% endfor %}
    {% if ns.tests == 0 %}
      {% do problems.append((node.name, 'no tests in its .yml file')) %}
    {% endif %}
  {% endfor %}
{% endif %}

{% if problems %}
  {% for name, problem in problems %}
select '{{ name }}' as model_name, '{{ problem }}' as problem
{% if not loop.last %}union all{% endif %}
  {% endfor %}
{% else %}
select null as model_name, null as problem where false
{% endif %}
