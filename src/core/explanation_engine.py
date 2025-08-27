# oracle_lcel_explainer.py - Oracle Schema Explainer using LangChain Expression Language

import os
from typing import Dict, List, Optional
from enum import Enum
import logging

from langchain_anthropic import ChatAnthropic
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_core.runnables import RunnablePassthrough, RunnableLambda, RunnableParallel
from langchain.memory import ConversationSummaryBufferMemory
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# Pydantic models for structured outputs
class TableInsight(BaseModel):
   """Insight about a specific table"""
   table_name: str = Field(description="Table name")
   observation: str = Field(description="What's interesting about this table")
   severity: str = Field(description="info, warning, or critical")


class SchemaAnalysis(BaseModel):
   """Complete schema analysis"""
   summary: str = Field(description="Executive summary in 2-3 sentences")
   domain: str = Field(description="Business domain (HR, Finance, etc.)")
   complexity_score: int = Field(description="1-10 complexity rating")
   main_entities: List[str] = Field(description="Core business entities")
   insights: List[TableInsight] = Field(description="Key observations")
   modernization_score: int = Field(description="1-10 how modern the schema is")


class ExplanationStyle(str, Enum):
   """Available explanation styles"""
   TECHNICAL = "technical"
   BUSINESS = "business"
   TUTORIAL = "tutorial"
   MIGRATION = "migration"


class OracleExplainerLCEL:
   """Oracle schema explainer using LCEL for composable AI workflows"""
   
   def __init__(self, anthropic_api_key: Optional[str] = None):
       """Initialize with API key and setup chains"""
       self.api_key = anthropic_api_key or os.getenv('ANTHROPIC_API_KEY')
       if not self.api_key:
           raise ValueError("Set ANTHROPIC_API_KEY environment variable")
       
       # Initialize LLMs - different configs for different tasks
       self.analyzer_llm = ChatAnthropic(
           model="claude-3-haiku-20240307",
           temperature=0.2,  # Low for consistent analysis
           api_key=self.api_key
       )
       
       self.explainer_llm = ChatAnthropic(
           model="claude-3-haiku-20240307",
           temperature=0.7,  # Higher for creative explanations
           api_key=self.api_key
       )
       
       # Initialize memory
       self.memory = ConversationSummaryBufferMemory(
           llm=self.analyzer_llm,
           return_messages=True,
           max_token_limit=1000
       )
       
       # Setup LCEL chains
       self._setup_chains()
       logger.info("OracleExplainerLCEL initialized successfully")
   
   def _setup_chains(self):
       """Setup all LCEL chains"""
       
       # 1. Schema Analysis Chain
       analysis_prompt = ChatPromptTemplate.from_messages([
           ("system", """You are an Oracle database expert analyzing schemas. 
           Focus on: architecture patterns, data modeling quality, and modernization opportunities."""),
           ("human", """Analyze this Oracle schema:
           
Database: {db_version}
Schema: {schema_name}
Tables: {table_count}

Table Details:
{table_details}

Relationships:
{relationships}

Provide a structured JSON analysis following the exact format specified.""")
       ])
       
       self.analysis_chain = (
           analysis_prompt 
           | self.analyzer_llm 
           | JsonOutputParser(pydantic_object=SchemaAnalysis)
       )
       
       # 2. Style-specific explanation chains
       self.explanation_chains = self._create_explanation_chains()
       
       # 3. Insight Enrichment Chain
       insight_prompt = ChatPromptTemplate.from_messages([
           ("system", "You add actionable recommendations to database insights."),
           ("human", "Enrich this insight with specific actionable advice:\n{insight}")
       ])
       
       self.insight_enrichment = (
           insight_prompt 
           | self.explainer_llm 
           | StrOutputParser()
       )
       
       # 4. Follow-up Question Chain
       self.followup_chain = (
           ChatPromptTemplate.from_messages([
               ("system", "You are an Oracle expert answering follow-up questions about a schema analysis."),
               MessagesPlaceholder(variable_name="history"),
               ("human", "{question}")
           ])
           | self.explainer_llm
           | StrOutputParser()
       )
       
       # 5. Master Pipeline
       self.master_pipeline = self._create_master_pipeline()
   
   def _create_explanation_chains(self) -> Dict:
       """Create different explanation style chains"""
       chains = {}
       
       # Technical explanation
       technical_prompt = ChatPromptTemplate.from_messages([
           ("system", """You are explaining an Oracle schema to developers and DBAs.
           Include: design patterns, performance considerations, and code examples."""),
           ("human", """Create a technical explanation based on:
           
Analysis: {analysis}
Schema Details: {schema_details}

Include practical SQL examples and best practices.""")
       ])
       
       chains[ExplanationStyle.TECHNICAL] = (
           technical_prompt 
           | self.explainer_llm 
           | StrOutputParser()
       )
       
       # Business explanation
       business_prompt = ChatPromptTemplate.from_messages([
           ("system", """You are explaining an Oracle schema to business stakeholders.
           Focus on: business value, data insights, and strategic recommendations.
           Avoid ALL technical jargon."""),
           ("human", """Create a business-focused explanation based on:
           
Analysis: {analysis}

Explain what data this manages and why it matters to the business.""")
       ])
       
       chains[ExplanationStyle.BUSINESS] = (
           business_prompt 
           | self.explainer_llm 
           | StrOutputParser()
       )
       
       # Tutorial explanation
       tutorial_prompt = ChatPromptTemplate.from_messages([
           ("system", "You are creating a hands-on tutorial for learning this schema."),
           ("human", """Create a tutorial based on:
           
Analysis: {analysis}
Schema Details: {schema_details}

Include:
- Learning objectives
- Prerequisites
- 3-5 hands-on exercises with SQL
- Common queries to try""")
       ])
       
       chains[ExplanationStyle.TUTORIAL] = (
           tutorial_prompt 
           | self.explainer_llm 
           | StrOutputParser()
       )
       
       return chains
   
   def _create_master_pipeline(self):
       """Create the main LCEL pipeline"""
       
       def fetch_schema_info(inputs: Dict) -> Dict:
           """Fetch schema information from Oracle"""
           connector = inputs['connector']
           return self._fetch_schema_details(connector)
       
       def format_for_analysis(schema_info: Dict) -> Dict:
           """Format schema info for analysis"""
           return {
               'db_version': schema_info['version'],
               'schema_name': schema_info['schema'],
               'table_count': len(schema_info['tables']),
               'table_details': self._format_table_details(schema_info['tables']),
               'relationships': self._format_relationships(schema_info['tables'])
           }
       
       def enrich_insights(analysis: Dict) -> List[str]:
           """Enrich top insights with actionable advice"""
           enriched = []
           # Handle both dict and Pydantic model
           insights = analysis.get('insights', []) if isinstance(analysis, dict) else analysis.insights
           
           for insight in insights[:3]:  # Top 3
               # Extract fields whether it's dict or object
               table_name = insight.get('table_name') if isinstance(insight, dict) else insight.table_name
               observation = insight.get('observation') if isinstance(insight, dict) else insight.observation
               
               enriched_text = self.insight_enrichment.invoke({
                   'insight': f"{table_name}: {observation}"
               })
               enriched.append(enriched_text)
           return enriched
       
       def create_explanation_lambda(style_key):
           """Create a lambda that captures the style parameter"""
           def generate_explanation(x):
               return self._generate_explanation(
                   x['analysis'], 
                   x['formatted_data'],
                   style_key
               )
           return generate_explanation
       
       # Main pipeline using LCEL
       def build_pipeline(inputs: Dict):
           style = inputs['style']
           
           pipeline = (
               # Step 1: Fetch and format schema
               RunnableLambda(fetch_schema_info)
               | RunnableLambda(format_for_analysis)
               
               # Step 2: Parallel - analyze and keep formatted data
               | RunnableParallel(
                   analysis=self.analysis_chain,
                   formatted_data=RunnablePassthrough()
               )
               
               # Step 3: Parallel - enrich insights and generate explanation
               | RunnableParallel(
                   analysis=lambda x: x['analysis'],
                   enriched_insights=lambda x: enrich_insights(x['analysis']),
                   explanation=create_explanation_lambda(style)
               )
           )
           
           return pipeline
       
       # Return a lambda that builds the pipeline with inputs
       return RunnableLambda(lambda inputs: build_pipeline(inputs).invoke(inputs))
   
   def analyze_and_explain(self, connector, style: ExplanationStyle = ExplanationStyle.TECHNICAL) -> Dict:
       """
       Main entry point - analyzes schema and generates explanation
       
       Args:
           connector: OracleConnector instance
           style: ExplanationStyle enum value
           
       Returns:
           Dict with analysis, explanation, and enriched insights
       """
       logger.info(f"Starting analysis with style: {style.value}")
       
       try:
           result = self.master_pipeline.invoke({
               'connector': connector,
               'style': style
           })
           
           # Get analysis dict
           analysis = result['analysis']
           analysis_dict = analysis.model_dump() if hasattr(analysis, 'model_dump') else analysis
           
           # Save to memory
           self.memory.save_context(
               {"input": f"Analyzed schema {connector.user}"},
               {"output": analysis_dict.get('summary', 'Analysis completed')}
           )
           
           return {
               'analysis': analysis_dict,
               'explanation': result['explanation'],
               'enriched_insights': result['enriched_insights'],
               'style': style.value
           }
           
       except Exception as e:
           logger.error(f"Pipeline failed: {e}")
           raise
   
   def ask_followup(self, question: str) -> str:
       """Handle follow-up questions using conversation memory"""
       logger.info(f"Processing follow-up: {question}")
       
       response = self.followup_chain.invoke({
           'question': question,
           'history': self.memory.chat_memory.messages
       })
       
       # Update memory
       self.memory.save_context(
           {"input": question},
           {"output": response[:200] + "..."}
       )
       
       return response
   
   def _generate_explanation(self, analysis: Dict, 
                           schema_details: Dict, 
                           style: ExplanationStyle) -> str:
       """Generate explanation based on selected style"""
       chain = self.explanation_chains.get(
           style, 
           self.explanation_chains[ExplanationStyle.TECHNICAL]
       )
       
       # Ensure analysis is a dict
       analysis_dict = analysis.model_dump() if hasattr(analysis, 'model_dump') else analysis
       
       return chain.invoke({
           'analysis': analysis_dict,
           'schema_details': schema_details
       })
   
   def _fetch_schema_details(self, connector) -> Dict:
       """Fetch schema information from Oracle database"""
       schema_info = {
           'version': '',
           'schema': connector.user,
           'tables': {}
       }
       
       with connector.get_connection() as conn:
           cursor = conn.cursor()
           
           # Get database version
           cursor.execute("SELECT BANNER FROM V$VERSION WHERE ROWNUM = 1")
           schema_info['version'] = cursor.fetchone()[0]
           
           # Get table information
           cursor.execute("""
               SELECT 
                   t.table_name,
                   t.num_rows,
                   COUNT(DISTINCT c.column_name) as col_count,
                   COUNT(DISTINCT i.index_name) as idx_count,
                   MAX(CASE WHEN cons.constraint_type = 'P' THEN 1 ELSE 0 END) as has_pk
               FROM user_tables t
               LEFT JOIN user_tab_columns c ON t.table_name = c.table_name
               LEFT JOIN user_indexes i ON t.table_name = i.table_name
               LEFT JOIN user_constraints cons ON t.table_name = cons.table_name
               GROUP BY t.table_name, t.num_rows
               ORDER BY t.table_name
           """)
           
           for row in cursor:
               schema_info['tables'][row[0]] = {
                   'rows': row[1] or 0,
                   'columns': row[2],
                   'indexes': row[3],
                   'has_pk': bool(row[4]),
                   'foreign_keys': []
               }
           
           # Get foreign key relationships
           cursor.execute("""
               SELECT 
                   a.table_name,
                   b.table_name as referenced_table
               FROM user_constraints a
               JOIN user_constraints b ON a.r_constraint_name = b.constraint_name
               WHERE a.constraint_type = 'R'
           """)
           
           for row in cursor:
               if row[0] in schema_info['tables']:
                   schema_info['tables'][row[0]]['foreign_keys'].append(row[1])
           
           cursor.close()
       
       return schema_info
   
   def _format_table_details(self, tables: Dict) -> str:
       """Format table details for the prompt"""
       lines = []
       for name, info in sorted(tables.items()):
           pk_status = "✓" if info['has_pk'] else "✗"
           fk_count = len(info['foreign_keys'])
           lines.append(
               f"{name}: {info['columns']} columns, {info['rows']:,} rows, "
               f"{info['indexes']} indexes, PK:{pk_status}, {fk_count} FKs"
           )
       return "\n".join(lines)
   
   def _format_relationships(self, tables: Dict) -> str:
       """Format foreign key relationships"""
       relationships = []
       for table_name, info in sorted(tables.items()):
           for ref_table in info['foreign_keys']:
               relationships.append(f"{table_name} → {ref_table}")
       
       return "\n".join(relationships) if relationships else "No foreign key relationships found"