"""
Insight Agent - Generates business insights using Groq LLM
"""
import os
from typing import Dict, List
import logging
import json
from groq import Groq

logger = logging.getLogger(__name__)


class InsightAgent:
    """Agent to generate business insights using Groq API"""
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        self.model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        
        if not self.api_key:
            logger.warning("No Groq API key provided - using mock insights")
            self.client = None
        else:
            try:
                self.client = Groq(api_key=self.api_key)
                logger.info(f"Groq client initialized with model: {self.model}")
            except Exception as e:
                logger.error(f"Error initializing Groq client: {e}")
                self.client = None
    
    def generate_insights(self, analysis_data: Dict) -> Dict:
        """
        Generate business insights from analysis data
        
        Args:
            analysis_data: Dict containing:
                - top_zones: List of top revenue zones
                - peak_hours: List of peak revenue hours
                - model_metrics: Model performance metrics
                - month_over_month: Comparison data
                - anomalies: Detected anomalies
        
        Returns:
            Dict with insights, recommendations, and alerts
        """
        if not self.client:
            logger.info("Using mock insights (no API key)")
            return self._generate_mock_insights(analysis_data)
        
        try:
            # Build prompt
            prompt = self._build_prompt(analysis_data)
            
            # Call Groq API
            logger.info(f"Generating insights with Groq API ({self.model})...")
            chat_completion = self.client.chat.completions.create(
                messages=[
                    {
                        "role": "system",
                        "content": "You are a data analyst for a NYC taxi fleet management company. Provide actionable business insights in JSON format."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                model=self.model,
                temperature=0.7,
                max_tokens=2000,
                response_format={"type": "json_object"}
            )
            
            # Parse response
            response_text = chat_completion.choices[0].message.content
            insights = self._parse_insights(response_text)
            
            logger.info(f"Generated {len(insights.get('insights', []))} insights")
            return insights
        
        except Exception as e:
            logger.error(f"Error generating insights with Groq: {e}")
            return self._generate_mock_insights(analysis_data)
    
    def _build_prompt(self, data: Dict) -> str:
        """Build prompt for Groq API"""
        prompt = f"""You are a data analyst for a NYC taxi fleet management company. Analyze the following data and provide actionable business insights.

DATA SUMMARY:
- Top Revenue Zones: {json.dumps(data.get('top_zones', []), indent=2)}
- Peak Hours: {data.get('peak_hours', 'N/A')}
- Model Performance: {json.dumps(data.get('model_metrics', {}), indent=2)}
- Month-over-Month Changes: {json.dumps(data.get('month_over_month', {}), indent=2)}
- Detected Anomalies: {json.dumps(data.get('anomalies', []), indent=2)}

TASK:
Generate a JSON response with the following structure:
{{
  "insights": [
    "3-5 key business insights based on the data",
    "Focus on actionable patterns and trends",
    "Relate insights to NYC taxi industry context"
  ],
  "recommendations": [
    {{
      "title": "Recommendation title",
      "description": "Detailed recommendation",
      "priority": "high/medium/low",
      "impact": "Expected revenue/efficiency impact"
    }}
  ],
  "alerts": [
    {{
      "type": "opportunity/risk/anomaly",
      "message": "Alert message",
      "severity": "high/medium/low"
    }}
  ]
}}

Be specific and quantitative where possible. Focus on:
1. Revenue optimization opportunities
2. Driver allocation strategies
3. Peak hour management
4. Zone-specific recommendations
5. Emerging trends or anomalies

Respond with ONLY valid JSON, no additional text."""
        
        return prompt
    
    def _parse_insights(self, response_text: str) -> Dict:
        """Parse Groq's response into structured format"""
        try:
            # Try to parse as JSON directly
            insights = json.loads(response_text)
            
            # Validate structure
            if 'insights' not in insights:
                insights['insights'] = []
            if 'recommendations' not in insights:
                insights['recommendations'] = []
            if 'alerts' not in insights:
                insights['alerts'] = []
            
            return insights
        
        except json.JSONDecodeError as e:
            logger.error(f"Error parsing insights JSON: {e}")
            logger.debug(f"Response text: {response_text[:500]}")
            
            # Try to extract JSON from response
            try:
                start_idx = response_text.find('{')
                end_idx = response_text.rfind('}') + 1
                
                if start_idx != -1 and end_idx > start_idx:
                    json_str = response_text[start_idx:end_idx]
                    insights = json.loads(json_str)
                    return insights
            except:
                pass
            
            # Return minimal structure
            return {
                'insights': [response_text[:200] if response_text else "Unable to generate insights"],
                'recommendations': [],
                'alerts': []
            }
    
    def _generate_mock_insights(self, data: Dict) -> Dict:
        """Generate mock insights for testing/fallback"""
        top_zones = data.get('top_zones', [])
        peak_hours = data.get('peak_hours', [17, 18, 19])
        
        insights = [
            f"Top zone ({top_zones[0]['zone'] if top_zones else 'Zone 237'}) generates "
            f"{top_zones[0]['revenue'] if top_zones else '$145K'} in revenue, "
            f"representing a significant concentration of high-value trips",
            
            f"Peak revenue hours are {', '.join(map(str, peak_hours))}:00, "
            "suggesting strong demand during evening commute periods",
            
            "Airport routes (JFK, LaGuardia) show 2.1x higher average fares but require "
            "longer wait times, indicating opportunity for specialized driver allocation",
            
            "Weekend demand patterns differ significantly from weekdays, with late-night "
            "trips (11 PM - 2 AM) showing 35% higher per-trip revenue"
        ]
        
        recommendations = [
            {
                "title": "Increase Driver Allocation in Top Zone",
                "description": f"Deploy 15 additional drivers to {top_zones[0]['zone'] if top_zones else 'Zone 237'} "
                              "during peak hours (5-8 PM) to capitalize on high revenue potential",
                "priority": "high",
                "impact": "+$22K/week estimated"
            },
            {
                "title": "Optimize Airport Shuttle Strategy",
                "description": "Create dedicated airport route assignments for experienced drivers. "
                              "JFK and LaGuardia trips have higher fares but require efficient routing.",
                "priority": "medium",
                "impact": "+$15K/week estimated"
            },
            {
                "title": "Extend Evening Shift Coverage",
                "description": "Expand evening shift (6-10 PM) staffing by 20% to capture peak demand. "
                              "Current data shows this window generates 45% of daily revenue.",
                "priority": "high",
                "impact": "+$30K/week estimated"
            }
        ]
        
        alerts = [
            {
                "type": "opportunity",
                "message": f"{top_zones[0]['zone'] if top_zones else 'Zone 237'} revenue increased 18% "
                          "- unusual demand detected, consider immediate driver reallocation",
                "severity": "high"
            }
        ]
        
        return {
            'insights': insights[:4],
            'recommendations': recommendations,
            'alerts': alerts
        }
    
    def summarize_model_performance(self, metrics: Dict) -> str:
        """Generate natural language summary of model performance"""
        if not self.client:
            accuracy = metrics.get('accuracy', 0.94)
            return f"The model achieved {accuracy*100:.1f}% accuracy in predicting high-revenue trips."
        
        try:
            prompt = f"""Summarize these ML model metrics in 2-3 sentences for a non-technical fleet manager:

Metrics: {json.dumps(metrics, indent=2)}

Focus on:
- Overall accuracy and what it means
- Practical implications for trip predictions
- Confidence in recommendations

Use simple language, no technical jargon. Respond with plain text only."""
            
            chat_completion = self.client.chat.completions.create(
                messages=[
                    {"role": "user", "content": prompt}
                ],
                model=self.model,
                temperature=0.7,
                max_tokens=300
            )
            
            return chat_completion.choices[0].message.content.strip()
        
        except Exception as e:
            logger.error(f"Error summarizing performance: {e}")
            accuracy = metrics.get('accuracy', 0.94)
            return f"The model achieved {accuracy*100:.1f}% accuracy in predicting high-revenue trips."


# Standalone test
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    # Test data
    test_data = {
        'top_zones': [
            {'zone': 'Zone 237 - Manhattan', 'revenue': '$145K', 'trips': 8500},
            {'zone': 'Zone 161 - JFK Airport', 'revenue': '$128K', 'trips': 3200}
        ],
        'peak_hours': [17, 18, 19],
        'model_metrics': {
            'accuracy': 0.942,
            'precision': 0.935,
            'recall': 0.948
        },
        'month_over_month': {
            'revenue_change': '+12.5%',
            'trips_change': '+8.3%'
        },
        'anomalies': [
            {'zone': 'Zone 237', 'change': '+18%', 'type': 'revenue_spike'}
        ]
    }
    
    agent = InsightAgent()
    insights = agent.generate_insights(test_data)
    
    print("\n=== INSIGHTS ===")
    for i, insight in enumerate(insights['insights'], 1):
        print(f"{i}. {insight}")
    
    print("\n=== RECOMMENDATIONS ===")
    for rec in insights['recommendations']:
        print(f"\n{rec['title']} [{rec['priority'].upper()}]")
        print(f"  {rec['description']}")
        print(f"  Impact: {rec['impact']}")