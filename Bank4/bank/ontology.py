"""Generate the OWL vocabulary and native virtual graph mappings."""
from rdflib import Graph, Namespace, OWL, RDFS, RDF, URIRef
from .common import ROOT
NS='https://bank4.example/'
B=Namespace(NS)
# class: (relation, key, object links, data attributes)
ENTITIES={
 'Branch':('branches','branch_id',{},''),
 'Representative':('service_representatives','representative_id',{'worksAt':('Branch','branch_id')},'active'),
 'Customer':('customers','customer_id',{'belongsTo':('Branch','branch_id'),'managedBy':('Representative','assigned_representative_id')},'account_status marketing_consent'),
 'Product':('products','product_id',{},'unit_price_ils'),
 'PricingPlan':('pricing_plans','plan_id',{'covers':('Product','covered_product_id')},'valid_from valid_to monthly_fee_ils included_quantity overage_unit_price_ils active terms_version'),
 'CustomerProductAssignment':('customer_products','assignment_id',{'holder':('Customer','customer_id'),'assignedProduct':('Product','product_id'),'onPlan':('PricingPlan','plan_id')},'effective_from effective_to row_version'),
 'ServiceAction':('purchases','purchase_id',{'usedBy':('Customer','customer_id'),'uses':('Product','product_id')},'purchased_at quantity'),
 'Bill':('billing_history','billing_id',{'billedTo':('Customer','customer_id'),'billedFor':('Product','product_id')},'billing_period total_charge_ils'),
 'ServiceCase':('service_cases','service_case_id',{'openedBy':('Customer','customer_id')},'opened_at resolved_at requires_resolution_before_marketing'),
 'RiskAssessment':('risk_scores','assessment_id',{'assesses':('Customer','customer_id')},'risk_score threshold as_of model_version feature_version'),
 'Offer':('offers','offer_id}/{offer_version',{'offeredTo':('Customer','customer_id'),'currentPlan':('PricingPlan','current_plan_id'),'alternative':('PricingPlan','proposed_plan_id')},'offer_version status'),
 'HumanDecision':('human_decisions','decision_id',{'decides':('Offer','offer_id}/{offer_version')},'decision actor_id decided_at'),
 'PlanChangeOrder':('plan_change_orders','change_order_id',{'implementsOffer':('Offer','offer_id}/{offer_version')},'effective_at status'),
 'RetentionCase':('retention_cases','retention_case_id',{'concerns':('Offer','offer_id}/{offer_version'),'owner':('Representative','assigned_retention_rep_id'),'caseCustomer':('Customer','customer_id')},'case_status follow_up_permission do_not_contact')}
def iri(kind,key):
    return ':'+kind+'/{'+key+'}'
def build():
    g=Graph()
    g.bind('bank',B)
    g.add((URIRef(NS),RDF.type,OWL.Ontology))
    mappings=[]
    def mapping(label,target,query):
        mappings.append(f'mappingId\t{label}\ntarget\t{target} .\nsource\t{query}')
    for kind,(table,key,links,attrs) in ENTITIES.items():
        g.add((B[kind],RDF.type,OWL.Class))
        subj=iri(kind,key)
        terms=['a :'+kind]
        for rel,(dest,col) in links.items():
            for predicate,value in [(RDF.type,OWL.ObjectProperty),(RDFS.domain,B[kind]),(RDFS.range,B[dest])]:
                g.add((B[rel],predicate,value))
            terms.append(':'+rel+' '+iri(dest,col))
        for col in attrs.split():
            g.add((B[col],RDF.type,OWL.DatatypeProperty))
            terms.append(':'+col+' {'+col+'}')
        mapping(kind,subj+' '+' ; '.join(terms),'SELECT * FROM '+table)
    g.add((B.RetentionRepresentative,RDF.type,OWL.Class))
    g.add((B.RetentionRepresentative,RDFS.subClassOf,B.Representative))
    g.add((B.Representative,RDFS.subClassOf,B.Employee))
    g.add((B.Employee,RDF.type,OWL.Class))
    mapping('Skill',iri('Representative','representative_id')+' a :RetentionRepresentative',
            "SELECT representative_id FROM retention_representatives WHERE skill='RETENTION' AND active")
    g.serialize(ROOT/'graph/bank.owl',format='xml')
    (ROOT/'graph/bank.obda').write_text('[PrefixDeclaration]\n:\t'+NS+'\n\n[MappingDeclaration] @collection [[\n'+
                                      '\n\n'.join(mappings)+'\n]]\n')
if __name__=='__main__': build()
