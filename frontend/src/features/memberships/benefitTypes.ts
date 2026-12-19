export type BenefitQuote = {
  branch_id:string; customer_id:string; plan_id:string; plan_version_id:string; quote_hash:string;
  currency_code:string; subtotal:string; tax_amount:string; total_amount:string;
  definition:{name:string;kind:"MEMBERSHIP"|"PACKAGE";validity_days:number;discount_percent:string;
    eligible_branch_ids:string[];components:{service_id:string;service_name:string;quantity:number;allocated_value:string}[]};
  policy:{values:Record<string,boolean|string|number>};
  billing_policy:{default_tax_rate_percent:string;allow_credit_sales:boolean};
};
export type BenefitAccount = {
  id:string; customer_id:string; revision:number; kind:"MEMBERSHIP"|"PACKAGE"; plan_name:string;
  status:string; currency_code:string; started_on:string|null; expires_on:string|null; paused_until:string|null;
  discount_percent:string; eligible_here:boolean; eligible_branch_ids:string[];
  selling_branch_id:string; redeemable_value:string;
  components:{service_id:string;service_name:string;remaining_quantity:number}[];
  rules:Record<string,boolean|string|number>;can_manage:boolean;can_cancel:boolean;can_override_branches:boolean;
  purchase_invoice?:{id:string;branch_id:string;invoice_number:string;total_amount:string;paid_amount:string;balance_due:string};
};
export type BenefitPreview = {subtotal:string;prepaid_amount:string;discount_amount:string;tax_amount:string;total_amount:string;
  lines:{branch_service_id?:string;appointment_service_id?:string;product_id?:string;prepaid_amount?:string;benefit_discount_amount?:string;line_total:string}[]};
