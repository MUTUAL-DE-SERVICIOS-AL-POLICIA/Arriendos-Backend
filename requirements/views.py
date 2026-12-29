from rest_framework import status, generics
from rest_framework.response import Response
from .models import RateRequirement, Requirement,Requirement_Delivered
from .serializer import RateRequirementSerializer, RequirementSerializer, RateWithRelatedDataSerializer
from products.models import Rate
from customers.models import Customer_type
import math
from datetime import datetime
from django.db.models import Max, Func
from leases.models import Rental, Selected_Product
from Arriendos_Backend.util import required_fields
from .function import Make_Rental_Form
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from roles.permissions import HasModulePermission
from rest_framework.permissions import IsAuthenticated
from threadlocals.threadlocals import set_thread_variable
import logging

logger = logging.getLogger('business')

class Requirement_Api(generics.GenericAPIView):
    serializer_class = RequirementSerializer
    queryset = Requirement.objects.all()
    permission_classes = [IsAuthenticated, HasModulePermission]
    rbac_module = 'requirements'
    @swagger_auto_schema(
    operation_description="Lista de requisitos",
    )
    def get(self, request, *args, **kw):
        set_thread_variable('thread_user', request.user)
        try:
            page_num = int(request.GET.get('page', 0))
            limit_num = int(request.GET.get('limit', 10))
        except (ValueError, TypeError):
            return Response({"error": "Parámetros 'page' y 'limit' deben ser numéricos"}, status=status.HTTP_400_BAD_REQUEST)
        search_param = request.GET.get('search')
        requirements = Requirement.objects.filter(is_active = True).order_by('id')
        if search_param:
            requirements = requirements.filter(requirement_name__icontains=search_param)
        total_requirements = requirements.count()
        if limit_num == -1:
            paginated = requirements
        else:
            start_num = page_num * limit_num
            end_num = limit_num * (page_num + 1)
            paginated = requirements[start_num:end_num]
        serializer = self.serializer_class(paginated, many=True)
        return Response({
            "status": "success",
            "total": total_requirements,
            "page": page_num,
            "last_page": math.ceil(total_requirements/ limit_num) if limit_num > 0 else 0,
           'requirements': serializer.data,
        })
    @swagger_auto_schema(
    operation_description="Crear requisitos",
    )
    def post(self, request, *args, **kw):
        set_thread_variable('thread_user', request.user)
        serializer = self.serializer_class(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response({"data": {"requirement": serializer.data}}, status=status.HTTP_201_CREATED)
        else:
            return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

class Requirement_Detail(generics.GenericAPIView):
    queryset = Requirement.objects.all()
    serializer_class = RequirementSerializer
    permission_classes = [IsAuthenticated, HasModulePermission]
    rbac_module = 'requirements'
    def get_requirement(self, pk, *args, **kw):
        try:
            return Requirement.objects.get(pk=pk)
        except Requirement.DoesNotExist:
            return None

    def patch(self, request, pk, *args, **kw):
        set_thread_variable('thread_user', request.user)
        requirement = self.get_requirement(pk)
        if requirement == None:
            return Response({"error": "El requisito no existe"}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(requirement, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({"data": {"requirement": serializer.data}}, status=status.HTTP_200_OK)
        else:
            return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
    
    def delete(self, request, pk):
        set_thread_variable('thread_user', request.user)
        if not Requirement.objects.filter(pk=pk).exists():
            return Response({"error":"El requisito no existe"}, status=status.HTTP_404_NOT_FOUND)
        requirement = Requirement.objects.get(pk=pk)
        if requirement.is_active == True:
            requirement.is_active= False
            requirement.save()
            return Response({"message":"Requisito desactivado"}, status=status.HTTP_200_OK)
        else:
            requirement.is_active= True
            requirement.save()
            return Response({"message":"Requisito activado"}, status=status.HTTP_200_OK)
class RateWithRelatedDataView(generics.ListAPIView):
    queryset = Rate.objects.all()
    serializer_class = RateWithRelatedDataSerializer
    permission_classes = [IsAuthenticated, HasModulePermission]
    rbac_module = 'requirements'
    @swagger_auto_schema(
    operation_description="Lista de requisitos y tarifas",
    )
    def get(self, request):
        set_thread_variable('thread_user', request.user)
        try:
            page_num = int(request.GET.get('page', 0))
            limit_num = int(request.GET.get('limit', 10))
        except (ValueError, TypeError):
            return Response({"error": "Parámetros 'page' y 'limit' deben ser numéricos"}, status=status.HTTP_400_BAD_REQUEST)
        rates = Rate.objects.prefetch_related(
            'raterequirement_set', 'raterequirement_set__requirement', 'raterequirement_set__customer_type'
        ).order_by('id')
        total_rates = rates.count()
        if limit_num == -1:
            paginated = rates
        else:
            start_num = page_num * limit_num
            end_num = limit_num * (page_num + 1)
            paginated = rates[start_num:end_num]
        serializer = self.serializer_class(paginated, many=True)
        return Response({
            "status":"success",
            "total": total_rates,
            "page": page_num,
            "last_page": math.ceil(total_rates/ limit_num) if limit_num > 0 else 0,
            "rates": serializer.data
        })

request_body_schema = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    properties={
        'rate': openapi.Schema(type=openapi.TYPE_STRING),
        'requirement': openapi.Schema(
            type=openapi.TYPE_ARRAY,
            items=openapi.Schema(type=openapi.TYPE_INTEGER)
        ),
        'customer_type': openapi.Schema(
            type=openapi.TYPE_ARRAY,
            items=openapi.Schema(type=openapi.TYPE_INTEGER)
        ),
    }
)

class RateRequirement_Api(generics.GenericAPIView):
    serializer_class = RateRequirementSerializer
    queryset = RateRequirement.objects.all()
    permission_classes = [IsAuthenticated, HasModulePermission]
    rbac_module = 'requirements'

    @swagger_auto_schema(
    operation_description="Crear tarifa con tipo de cliente y requisitos",
    request_body=request_body_schema
    )
    def post(self, request, *args, **kwargs):
        set_thread_variable('thread_user', request.user)
        rate=request.data.get("rate")
        customer_types = request.data.get("customer_type")
        requirements = request.data.get("requirement")
        if rate is None or customer_types is None or requirements is None:
            return Response({"error": "Los datos enviados no son los correctos"}, status=status.HTTP_400_BAD_REQUEST)
        if Rate.objects.filter(name = rate).exists():
            return Response({"error": "La tarifa ya existe"}, status=status.HTTP_400_BAD_REQUEST)
        else:
            rate = Rate.objects.create(name = rate)
        rate=Rate.objects.get(pk=rate.id)
        for customer_type in customer_types:
            customer_type = Customer_type.objects.get(pk=customer_type)
            for requirement in requirements:
                if Requirement.objects.filter(pk=requirement).exists():
                    requirement = Requirement.objects.get(pk=requirement)
                    RateRequirement.objects.create(requirement = requirement, rate = rate, customer_type = customer_type)
        return Response({"message":"Tarifa creada con éxito"}, status=status.HTTP_201_CREATED)

request_body_schema = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    properties={
        'name': openapi.Schema(type=openapi.TYPE_STRING),
        'requirement': openapi.Schema(
            type=openapi.TYPE_ARRAY,
            items=openapi.Schema(type=openapi.TYPE_INTEGER)
        ),
        'customer_type': openapi.Schema(
            type=openapi.TYPE_ARRAY,
            items=openapi.Schema(type=openapi.TYPE_INTEGER)
        ),
    }
)

class RateRequirement_Detail(generics.GenericAPIView):
    queryset = RateRequirement.objects.all()
    serializer_class = RateRequirementSerializer
    permission_classes = [IsAuthenticated, HasModulePermission]
    rbac_module = 'requirements'
    def get_raterequirement(self, pk, *args, **kw):
        try:
            return RateRequirement.objects.get(pk=pk)
        except RateRequirement.DoesNotExist:
            return None

    def get(self, request, pk, *args, **kw):
        set_thread_variable('thread_user', request.user)
        raterequirement = self.get_raterequirement(pk=pk)
        if raterequirement == None:
            return Response({"error": "No existe el requisito asignado a la tarifa"}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(raterequirement)
        return Response({"data": {"raterequirement": serializer.data}}, status=status.HTTP_200_OK)

    @swagger_auto_schema(
    operation_description="Editar tarifa con tipo de cliente y requisitos",
    request_body=request_body_schema
    )

    def patch(self, request, pk, *args, **kw):
        set_thread_variable('thread_user', request.user)
        name=request.data.get("name")
        customer_types = request.data.get("customer_type")
        rate_requirements = request.data.get("requirement")
        rates_group = RateRequirement.objects.filter(rate=pk)
        if not customer_types:
            return Response({"error": "Se requiere al menos un tipo de cliente"}, status=status.HTTP_400_BAD_REQUEST)
        if name is not None:
            try:
                rate_name=Rate.objects.get(pk=pk)
            except Rate.DoesNotExist:
                return Response({"error": "Tarifa no encontrada"}, status=status.HTTP_404_NOT_FOUND)
            rate_name.name= name
            rate_name.save()
        
        for rate_group in rates_group:
            rate_group.is_active = False
            rate_group.save()
        for customer_type in customer_types:
            customer = RateRequirement.objects.filter(customer_type_id=customer_type, rate_id= pk).exists()
            if customer:
                for rate_requirement in rate_requirements:
                    requirement = RateRequirement.objects.filter(requirement_id=rate_requirement, customer_type_id = customer_type, rate_id=pk).exists()
                    if requirement:
                        requirement = RateRequirement.objects.get(requirement_id=rate_requirement, customer_type_id = customer_type, rate_id=pk)
                        requirement.is_active = True
                        requirement.save()
                    else:
                        try:
                            requirement = RateRequirement.objects.create(requirement_id=rate_requirement, customer_type_id=customer_type, rate_id=pk)
                        except Exception as e:
                            logger.warning(f"RATE_REQUIREMENT_CREATE_ERROR: rate={pk} customer_type={customer_type} error={str(e)}")
                            return Response({"error":"No se pudo agregar el cliente y tarifa"}, status=status.HTTP_400_BAD_REQUEST)
            else:
                for rate_requirement in rate_requirements:
                    new_customer = RateRequirement.objects.create(requirement_id=rate_requirement, customer_type_id=customer_type, rate_id=pk)
        return Response({"message":"Tarifa actualizada con éxito"}, status=status.HTTP_200_OK)

rental = openapi.Parameter('rental', in_=openapi.IN_QUERY, type=openapi.TYPE_INTEGER)
class Requirements_customer(generics.GenericAPIView):
    permission_classes = [IsAuthenticated, HasModulePermission]
    rbac_module = 'requirements'
    @swagger_auto_schema(
     operation_description="Requisitos requeridos y opcionales",
     manual_parameters=[rental],
     )
    def get(self, request):
        set_thread_variable('thread_user', request.user)
        rental_id = request.GET.get('rental', None)
        if not rental_id:
            return Response({"error": "Parámetro 'rental' requerido"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            selected_product = Selected_Product.objects.filter(rental_id=rental_id).first()
            if selected_product is None:
                return Response({"error": "No hay productos seleccionados para este alquiler"}, status=status.HTTP_404_NOT_FOUND)
            rate_id = selected_product.product.rate.id
            rate_requirement = RateRequirement.objects.filter(rate_id=rate_id).first()
            if rate_requirement is None:
                return Response({"error": "No hay requisitos definidos para esta tarifa"}, status=status.HTTP_404_NOT_FOUND)
            customer_type = rate_requirement.customer_type
            required_requirements = RateRequirement.objects.filter(customer_type=customer_type)
            required_requirements_list =  []
            for required_requirement in required_requirements:
                required_requirement_data ={
                    "id":required_requirement.requirement.id,
                    "name":required_requirement.requirement.requirement_name,
                    "is_active":required_requirement.requirement.is_active
                }
                required_requirements_list.append(required_requirement_data)
            all_requirements = Requirement.objects.all()
            required_requirement_ids = [req['id'] for req in required_requirements_list]
            other_requirements = all_requirements.exclude(id__in=required_requirement_ids)
            other_requirements_list = []
            for requirement in other_requirements:
                other_requirement_data = {
                    "id":requirement.id,
                    "name": requirement.requirement_name,
                    "is_active": requirement.is_active
                }
                other_requirements_list.append(other_requirement_data)
            return Response({"data": {"required_requirements": required_requirements_list,"optional_requirements":other_requirements_list}}, status=status.HTTP_200_OK)
        except (Rental.DoesNotExist, AttributeError) as e:
            return Response({"error": f"Error al obtener requisitos: {str(e)}"}, status=status.HTTP_404_NOT_FOUND)

request_body_schema = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    properties={
        'rental': openapi.Schema(type=openapi.TYPE_INTEGER),
        'list_requirements': openapi.Schema(
            type=openapi.TYPE_ARRAY,
            items=openapi.Schema(type=openapi.TYPE_INTEGER)
        ),
    }
)
class ExtractNumber(Func):
    function = 'CAST'
    template = "%(function)s(SUBSTRING(%(expressions)s FROM '^[0-9]+') AS INTEGER)"
class Register_delivered_requirement(generics.ListAPIView):
        permission_classes = [IsAuthenticated, HasModulePermission]
        rbac_module = 'requirements'
        rbac_export = True

        @staticmethod
        def rbac_export_condition(request):
            # Sin list_requirements solo genera/retorna el PDF de reserva.
            # Con list_requirements registra requisitos: exige requirements.add.
            return not request.data.get('list_requirements')

        @swagger_auto_schema(
        operation_description="Registro de requisitos entregados",
        request_body=request_body_schema
        )

        def post(self, request, *args, **kwargs):
            set_thread_variable('thread_user', request.user)
            validated_fields = ["rental"]
            error_message = required_fields(request, validated_fields)
            if error_message:
                return Response(error_message, status=400)
            rental_id = request.data["rental"]
            list_requirements = request.data.get("list_requirements")
            try:
                if list_requirements:
                    rental = Rental.objects.get(pk=rental_id)
                    all_delivered = all(
                        Requirement_Delivered.objects.filter(
                            requirement_id=req, rental_id=rental_id
                        ).exists()
                        for req in list_requirements
                    )
                    if all_delivered:
                        return Make_Rental_Form(request, rental_id)
                    for requirement in list_requirements:
                        requirement_delivered = Requirement_Delivered()
                        requirement_register=Requirement.objects.get(pk=requirement)
                        requirement_delivered.rental = rental
                        requirement_delivered.requirement = requirement_register
                        requirement_delivered.save()

                    now = datetime.now()
                    year = now.year
                    max_contract_number = Rental.objects.filter(
                        contract_number__endswith=f'-{year}'
                    ).annotate(
                        contract_number_integer=ExtractNumber('contract_number')
                    ).aggregate(
                        max_contract_number=Max('contract_number_integer')
                    )['max_contract_number']
                    if max_contract_number is None:
                        max_contract_number = 0
                    contract_number = '{}-{}'.format(max_contract_number +1, year)
                    rental.contract_number = contract_number
                    rental.save()
                    return Make_Rental_Form(request, rental_id)
                else:
                    return Make_Rental_Form(request, rental_id)
            except Rental.DoesNotExist:
                    return Response({"error": "El alquiler no existe."}, status=status.HTTP_404_NOT_FOUND)
