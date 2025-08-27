"""
Oracle Schema Explorer
Provides comprehensive schema analysis and exploration capabilities
"""

import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import pandas as pd
from tabulate import tabulate

logger = logging.getLogger(__name__)


@dataclass
class TableDetails:
    """Detailed information about a table"""
    name: str
    owner: str
    num_rows: Optional[int] = None
    last_analyzed: Optional[datetime] = None
    comments: Optional[str] = None
    columns: List[Dict[str, Any]] = field(default_factory=list)
    indexes: List[Dict[str, Any]] = field(default_factory=list)
    constraints: List[Dict[str, Any]] = field(default_factory=list)
    triggers: List[Dict[str, Any]] = field(default_factory=list)


class SchemaExplorer:
    """Explore and analyze Oracle database schemas"""
    
    def __init__(self, connector):
        """
        Initialize SchemaExplorer with an OracleConnector instance
        
        Args:
            connector: OracleConnector instance
        """
        self.connector = connector
        
    def get_schema_summary(self, schema_name: str) -> Dict[str, int]:
        """Get a summary of all objects in the schema"""
        with self.connector.get_connection() as conn:
            cursor = conn.cursor()
            
            query = """
                SELECT object_type, COUNT(*) as count
                FROM all_objects
                WHERE owner = :schema_name
                GROUP BY object_type
                ORDER BY COUNT(*) DESC
            """
            
            cursor.execute(query, schema_name=schema_name.upper())
            
            summary = {}
            for row in cursor:
                summary[row[0]] = row[1]
                
            cursor.close()
            return summary
    
    def list_tables(self, schema_name: str, include_stats: bool = True) -> pd.DataFrame:
        """List all tables in the schema with basic information"""
        with self.connector.get_connection() as conn:
            cursor = conn.cursor()
            
            query = """
                SELECT 
                    t.table_name,
                    t.num_rows,
                    t.last_analyzed,
                    t.tablespace_name,
                    tc.comments,
                    COUNT(DISTINCT c.column_name) as column_count
                FROM all_tables t
                LEFT JOIN all_tab_comments tc 
                    ON t.owner = tc.owner AND t.table_name = tc.table_name
                LEFT JOIN all_tab_columns c
                    ON t.owner = c.owner AND t.table_name = c.table_name
                WHERE t.owner = :schema_name
                GROUP BY t.table_name, t.num_rows, t.last_analyzed, 
                         t.tablespace_name, tc.comments
                ORDER BY t.table_name
            """
            
            cursor.execute(query, schema_name=schema_name.upper())
            
            columns = ['table_name', 'num_rows', 'last_analyzed', 
                      'tablespace_name', 'comments', 'column_count']
            rows = cursor.fetchall()
            cursor.close()
            
            df = pd.DataFrame(rows, columns=columns)
            return df
    
    def get_table_details(self, schema_name: str, table_name: str) -> TableDetails:
        """Get comprehensive details about a specific table"""
        table = TableDetails(name=table_name.upper(), owner=schema_name.upper())
        
        with self.connector.get_connection() as conn:
            # Get table info
            cursor = conn.cursor()
            query = """
                SELECT num_rows, last_analyzed, 
                       (SELECT comments FROM all_tab_comments 
                        WHERE owner = :schema_name AND table_name = :table_name)
                FROM all_tables
                WHERE owner = :schema_name AND table_name = :table_name
            """
            cursor.execute(query, schema_name=schema_name.upper(), table_name=table_name.upper())
            row = cursor.fetchone()
            if row:
                table.num_rows = row[0]
                table.last_analyzed = row[1]
                table.comments = row[2]
            
            # Get columns
            table.columns = self._get_table_columns(conn, schema_name, table_name)
            
            # Get indexes
            table.indexes = self._get_table_indexes(conn, schema_name, table_name)
            
            # Get constraints
            table.constraints = self._get_table_constraints(conn, schema_name, table_name)
            
            # Get triggers
            table.triggers = self._get_table_triggers(conn, schema_name, table_name)
            
            cursor.close()
            return table
    
    def _get_table_columns(self, conn, schema_name: str, table_name: str) -> List[Dict]:
        """Get column information for a table"""
        cursor = conn.cursor()
        query = """
            SELECT 
                c.column_id,
                c.column_name,
                c.data_type,
                c.data_length,
                c.data_precision,
                c.data_scale,
                c.nullable,
                c.data_default,
                cc.comments
            FROM all_tab_columns c
            LEFT JOIN all_col_comments cc
                ON c.owner = cc.owner 
                AND c.table_name = cc.table_name 
                AND c.column_name = cc.column_name
            WHERE c.owner = :schema_name AND c.table_name = :table_name
            ORDER BY c.column_id
        """
        
        cursor.execute(query, schema_name=schema_name.upper(), table_name=table_name.upper())
        
        columns = []
        for row in cursor:
            col_type = row[2]
            if row[3] and row[2] in ('VARCHAR2', 'CHAR'):
                col_type += f"({row[3]})"
            elif row[4] is not None:
                if row[5] is not None and row[5] > 0:
                    col_type += f"({row[4]},{row[5]})"
                else:
                    col_type += f"({row[4]})"
            
            columns.append({
                'position': row[0],
                'name': row[1],
                'type': col_type,
                'nullable': 'Y' if row[6] == 'Y' else 'N',
                'default': row[7],
                'comments': row[8]
            })
        
        cursor.close()
        return columns
    
    def _get_table_indexes(self, conn, schema_name: str, table_name: str) -> List[Dict]:
        """Get index information for a table"""
        cursor = conn.cursor()
        query = """
            SELECT 
                i.index_name,
                i.index_type,
                i.uniqueness,
                i.status,
                LISTAGG(ic.column_name, ', ') WITHIN GROUP (ORDER BY ic.column_position) as columns
            FROM all_indexes i
            JOIN all_ind_columns ic 
                ON i.owner = ic.index_owner AND i.index_name = ic.index_name
            WHERE i.owner = :schema_name AND i.table_name = :table_name
            GROUP BY i.index_name, i.index_type, i.uniqueness, i.status
            ORDER BY i.index_name
        """
        
        cursor.execute(query, schema_name=schema_name.upper(), table_name=table_name.upper())
        
        indexes = []
        for row in cursor:
            indexes.append({
                'name': row[0],
                'type': row[1],
                'unique': row[2],
                'status': row[3],
                'columns': row[4]
            })
        
        cursor.close()
        return indexes
    
    def _get_table_constraints(self, conn, schema_name: str, table_name: str) -> List[Dict]:
        """Get constraint information for a table"""
        cursor = conn.cursor()
        query = """
            SELECT 
                c.constraint_name,
                c.constraint_type,
                c.status,
                c.search_condition,
                LISTAGG(cc.column_name, ', ') WITHIN GROUP (ORDER BY cc.position) as columns,
                r.table_name as ref_table,
                rc.column_name as ref_column
            FROM all_constraints c
            LEFT JOIN all_cons_columns cc 
                ON c.owner = cc.owner AND c.constraint_name = cc.constraint_name
            LEFT JOIN all_constraints r
                ON c.r_owner = r.owner AND c.r_constraint_name = r.constraint_name
            LEFT JOIN all_cons_columns rc
                ON r.owner = rc.owner AND r.constraint_name = rc.constraint_name
            WHERE c.owner = :schema_name AND c.table_name = :table_name
            GROUP BY c.constraint_name, c.constraint_type, c.status, 
                     c.search_condition, r.table_name, rc.column_name
            ORDER BY DECODE(c.constraint_type, 'P', 1, 'U', 2, 'R', 3, 'C', 4, 5), 
                     c.constraint_name
        """
        
        cursor.execute(query, schema_name=schema_name.upper(), table_name=table_name.upper())
        
        constraints = []
        for row in cursor:
            constraint = {
                'name': row[0],
                'type': self._decode_constraint_type(row[1]),
                'status': row[2],
                'columns': row[4]
            }
            
            if row[1] == 'C':  # Check constraint
                constraint['condition'] = row[3]
            elif row[1] == 'R':  # Foreign key
                constraint['references'] = f"{row[5]}.{row[6]}"
                
            constraints.append(constraint)
        
        cursor.close()
        return constraints
    
    def _get_table_triggers(self, conn, schema_name: str, table_name: str) -> List[Dict]:
        """Get trigger information for a table"""
        cursor = conn.cursor()
        query = """
            SELECT 
                trigger_name,
                trigger_type,
                triggering_event,
                status,
                description
            FROM all_triggers
            WHERE owner = :schema_name AND table_name = :table_name
            ORDER BY trigger_name
        """
        
        cursor.execute(query, schema_name=schema_name.upper(), table_name=table_name.upper())
        
        triggers = []
        for row in cursor:
            triggers.append({
                'name': row[0],
                'type': row[1],
                'event': row[2],
                'status': row[3],
                'description': row[4]
            })
        
        cursor.close()
        return triggers
    
    def list_views(self, schema_name: str) -> pd.DataFrame:
        """List all views in the schema"""
        with self.connector.get_connection() as conn:
            cursor = conn.cursor()
            
            query = """
                SELECT 
                    view_name,
                    text_length,
                    status,
                    (SELECT COUNT(*) FROM all_tab_columns 
                     WHERE owner = v.owner AND table_name = v.view_name) as column_count,
                    (SELECT comments FROM all_tab_comments 
                     WHERE owner = v.owner AND table_name = v.view_name) as comments
                FROM all_views v
                WHERE owner = :schema_name
                ORDER BY view_name
            """
            
            cursor.execute(query, schema_name=schema_name.upper())
            
            columns = ['view_name', 'text_length', 'status', 'column_count', 'comments']
            rows = cursor.fetchall()
            cursor.close()
            
            return pd.DataFrame(rows, columns=columns)
    
    def list_procedures_functions(self, schema_name: str) -> pd.DataFrame:
        """List all procedures and functions in the schema"""
        with self.connector.get_connection() as conn:
            cursor = conn.cursor()
            
            query = """
                SELECT 
                    object_name,
                    object_type,
                    status,
                    created,
                    last_ddl_time
                FROM all_objects
                WHERE owner = :schema_name
                    AND object_type IN ('PROCEDURE', 'FUNCTION', 'PACKAGE', 'PACKAGE BODY')
                ORDER BY object_type, object_name
            """
            
            cursor.execute(query, schema_name=schema_name.upper())
            
            columns = ['name', 'type', 'status', 'created', 'last_modified']
            rows = cursor.fetchall()
            cursor.close()
            
            return pd.DataFrame(rows, columns=columns)
    
    def get_procedure_source(self, schema_name: str, procedure_name: str) -> str:
        """Get the source code of a procedure/function/package"""
        with self.connector.get_connection() as conn:
            cursor = conn.cursor()
            
            query = """
                SELECT text
                FROM all_source
                WHERE owner = :schema_name 
                    AND name = :proc_name
                ORDER BY type, line
            """
            
            cursor.execute(query, schema_name=schema_name.upper(), 
                         proc_name=procedure_name.upper())
            
            source_lines = [row[0] for row in cursor]
            cursor.close()
            
            return ''.join(source_lines)
    
    def analyze_dependencies(self, schema_name: str, object_name: str) -> Tuple[List, List]:
        """Analyze dependencies for an object"""
        with self.connector.get_connection() as conn:
            cursor = conn.cursor()
            
            # Objects that this object depends on
            query_deps = """
                SELECT 
                    referenced_owner,
                    referenced_name,
                    referenced_type
                FROM all_dependencies
                WHERE owner = :schema_name 
                    AND name = :object_name
                ORDER BY referenced_type, referenced_name
            """
            
            cursor.execute(query_deps, schema_name=schema_name.upper(), 
                         object_name=object_name.upper())
            depends_on = cursor.fetchall()
            
            # Objects that depend on this object
            query_refs = """
                SELECT 
                    owner,
                    name,
                    type
                FROM all_dependencies
                WHERE referenced_owner = :schema_name 
                    AND referenced_name = :object_name
                ORDER BY type, name
            """
            
            cursor.execute(query_refs, schema_name=schema_name.upper(), 
                         object_name=object_name.upper())
            referenced_by = cursor.fetchall()
            
            cursor.close()
            return depends_on, referenced_by
    
    def _decode_constraint_type(self, code: str) -> str:
        """Decode constraint type code"""
        types = {
            'P': 'PRIMARY KEY',
            'U': 'UNIQUE',
            'R': 'FOREIGN KEY',
            'C': 'CHECK',
            'V': 'WITH CHECK OPTION',
            'O': 'WITH READ ONLY'
        }
        return types.get(code, code)
    
    def print_table_details(self, table: TableDetails):
        """Pretty print table details"""
        print(f"\n{'='*80}")
        print(f"TABLE: {table.owner}.{table.name}")
        print(f"{'='*80}")
        
        if table.comments:
            print(f"Description: {table.comments}")
        if table.num_rows is not None:
            print(f"Rows: {table.num_rows:,}")
        if table.last_analyzed:
            print(f"Last Analyzed: {table.last_analyzed}")
        
        # Columns
        print(f"\n{'COLUMNS':-^80}")
        if table.columns:
            col_data = [[c['position'], c['name'], c['type'], 
                        c['nullable'], c['default'] or '', 
                        c['comments'] or ''] for c in table.columns]
            headers = ['#', 'Name', 'Type', 'Null', 'Default', 'Comments']
            print(tabulate(col_data, headers=headers, tablefmt='simple'))
        
        # Indexes
        if table.indexes:
            print(f"\n{'INDEXES':-^80}")
            idx_data = [[i['name'], i['type'], i['unique'], 
                        i['status'], i['columns']] for i in table.indexes]
            headers = ['Name', 'Type', 'Unique', 'Status', 'Columns']
            print(tabulate(idx_data, headers=headers, tablefmt='simple'))
        
        # Constraints
        if table.constraints:
            print(f"\n{'CONSTRAINTS':-^80}")
            for c in table.constraints:
                print(f"\n{c['name']} ({c['type']}) - {c['status']}")
                print(f"  Columns: {c['columns']}")
                if 'condition' in c:
                    print(f"  Condition: {c['condition']}")
                if 'references' in c:
                    print(f"  References: {c['references']}")
        
        # Triggers
        if table.triggers:
            print(f"\n{'TRIGGERS':-^80}")
            trg_data = [[t['name'], t['type'], t['event'], 
                        t['status']] for t in table.triggers]
            headers = ['Name', 'Type', 'Event', 'Status']
            print(tabulate(trg_data, headers=headers, tablefmt='simple'))
        
        print(f"\n{'='*80}")


# Utility functions for quick exploration
def quick_explore(connector, schema_name: str):
    """Quick exploration of a schema"""
    explorer = SchemaExplorer(connector)
    
    print(f"\nExploring Schema: {schema_name}")
    print("="*50)
    
    # Get summary
    summary = explorer.get_schema_summary(schema_name)
    print("\nObject Summary:")
    for obj_type, count in summary.items():
        print(f"  {obj_type}: {count}")
    
    # List tables
    tables_df = explorer.list_tables(schema_name)
    if not tables_df.empty:
        print(f"\n\nTables ({len(tables_df)}):")
        print(tables_df.to_string(index=False))
    
    # List views
    views_df = explorer.list_views(schema_name)
    if not views_df.empty:
        print(f"\n\nViews ({len(views_df)}):")
        print(views_df.to_string(index=False))
    
    # List procedures/functions
    procs_df = explorer.list_procedures_functions(schema_name)
    if not procs_df.empty:
        print(f"\n\nProcedures/Functions ({len(procs_df)}):")
        print(procs_df.to_string(index=False))
    
    return explorer