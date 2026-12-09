{# Generic test: fails for every row where the given SQL expression is not true.
   Works at model level or column level; column_name is accepted but not used. #}
{% test expression_is_true(model, expression, column_name=none) %}
select *
from {{ model }}
where not ({{ expression }})
{% endtest %}
