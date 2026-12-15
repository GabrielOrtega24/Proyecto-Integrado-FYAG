from rest_framework import serializers


class ConsultaCompras(serializers.Serializer):
    buscar = serializers.CharField(required=False, allow_blank=True, max_length=100, default="")
    pagina = serializers.IntegerField(required=False, min_value=1, max_value=100000, default=1)
    por_pagina = serializers.IntegerField(required=False, min_value=1, max_value=50, default=20)


def parametros_listado(request):
    if not {"buscar", "pagina", "por_pagina"}.intersection(request.query_params):
        return "", 1, 50, False
    parametros = ConsultaCompras(data=request.query_params)
    parametros.is_valid(raise_exception=True)
    datos = parametros.validated_data
    return datos["buscar"], datos["pagina"], datos["por_pagina"], True


def pagina_compras(datos, pagina, cantidad, paginado):
    if not paginado:
        return datos
    return {"results": datos[:cantidad], "pagina": pagina, "hay_siguiente": len(datos) > cantidad}
